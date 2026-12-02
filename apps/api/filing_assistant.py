"""Answer focused questions from reviewed annual debt notes."""

import os
import re
from datetime import date
from functools import lru_cache
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from apps.api.debt_notes import PublishedDebtNote
from apps.api.research import ELIGIBLE
from pipelines import debt_note_pilot as pilot

ASSISTANT_PATH = "/api/v1/filing-assistant"
EVIDENCE_VERSION = "g6.1-debt-notes"
Issuer = Literal["ITW", "DOV"]
Topic = Literal["maturities", "two_years", "revolver", "net_availability"]

QUESTIONS: dict[Topic, str] = {
    "maturities": "What is the reported debt maturity schedule?",
    "two_years": "How much debt comes due in the next two years?",
    "revolver": "How much of the revolving credit was undrawn at year-end?",
    "net_availability": "How much revolving credit was available to draw?",
}
QUESTION_PATTERNS = {
    "maturities": r"(?:what (?:is|was) the (?:reported )?debt maturity schedule|(?:show|list)(?: me)? (?:the )?(?:debt maturities|maturity schedule))",
    "two_years": r"how much (?:long term )?debt (?:comes?|is|falls?) due (?:in|over) the (?:next|first) (?:two|2) years(?: after year end)?",
    "revolver": r"(?:how much (?:of the )?(?:revolving credit|revolver) was undrawn(?: at year end)?|(?:what (?:is|was)|show me) the (?:nominal )?undrawn (?:revolver|commitment))",
    "net_availability": r"(?:how much (?:revolving credit|credit) (?:was|is) available to draw|(?:what (?:is|was)|show me) the net (?:revolver )?availability)",
}
ISSUER_CIKS = {"ITW": "0000049826", "DOV": "0000029905"}
ISSUER_LABELS = {"ITW": "Illinois Tool Works", "DOV": "Dover"}


class AssistantQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    ticker: Issuer
    question: str = Field(min_length=1, max_length=240)
    use_model: bool = False


class Citation(BaseModel):
    label: str
    url: str
    amount_usd: int


class Answer(BaseModel):
    status: Literal["answered", "unavailable", "unsupported", "confirm_topic"]
    message: str
    topic: Topic | None = None
    suggested_question: str | None = None
    evidence_version: str | None = None
    basis: date | None = None
    filed_on: date | None = None
    accession: str | None = None
    filing_url: str | None = None
    citations: list[Citation] = Field(default_factory=list)


@lru_cache(maxsize=1)
def reviewed_notes():
    return pilot.load_review()


def available():
    return os.environ.get("FILING_RUNTIME", "local") == "local" or os.environ.get("FILING_ASSISTANT_ENABLED") == "1"


def match_question(question, ticker):
    words = " ".join(re.findall(r"[a-z0-9]+", question.casefold()))
    # Removing a single reference to the selected issuer preserves the explicit issuer selector.
    issuer = ISSUER_LABELS[ticker].casefold()
    words = re.sub(rf"\b(?:{ticker.lower()}|{re.escape(issuer)}) s\b", "the", words, count=1)
    words = re.sub(rf"^(?:for )?(?:{ticker.lower()}|{re.escape(issuer)}) ", "", words, count=1)
    words = re.sub(rf" (?:for )?(?:{ticker.lower()}|{re.escape(issuer)})$", "", words, count=1)
    words = words.removesuffix(" and where was it disclosed")
    return next((topic for topic, pattern in QUESTION_PATTERNS.items() if re.fullmatch(pattern, words)), None)


def suggest_topic(question):
    """One opt-in model request for question matching, with no financial evidence sent."""
    key, model = os.environ.get("AI_GATEWAY_API_KEY"), os.environ.get("FILING_ASSISTANT_MODEL")
    if not key or not model:
        return None
    options = "\n".join(f"{topic} = {example}" for topic, example in QUESTIONS.items())
    try:
        response = httpx.post(
            "https://ai-gateway.vercel.sh/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": (
                        "Classify the user question. Return just the exact label for an equivalent supported "
                        "question. If uncertain or asked for another issuer, comparison, an explicit year, "
                        "current balances, another metric, or multiple answers, return unsupported. The selected "
                        "issuer and date are set elsewhere. Never answer the question itself.\n" + options
                    )},
                    {"role": "user", "content": question},
                ],
                "max_completion_tokens": 64,
            },
            timeout=4, follow_redirects=False, trust_env=False,
        )
        response.raise_for_status()
        suggestion = response.json()["choices"][0]["message"]["content"].strip()
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError):
        return None
    return suggestion if suggestion in QUESTIONS else None


def eligible_notes(connection, ticker, cutoff):
    reviewed = {
        accession: (filing, values)
        for accession, (filing, values) in reviewed_notes().items() if filing["ticker"] == ticker
    }
    if not reviewed:
        return {}
    filings = [filing for filing, _ in reviewed.values()]
    rows = connection.execute(f"""
        SELECT f.accession, f.form_type, f.filed_on, f.filing_url, p.ends_on AS report_end
        FROM core.filings AS f
        JOIN core.reporting_periods AS p ON p.period_id = f.report_period_id
        WHERE f.cik = %(cik)s AND p.ends_on = ANY(%(periods)s)
            AND f.form_type IN ('10-K', '10-K/A') AND {ELIGIBLE}
        ORDER BY p.ends_on DESC, f.filed_on DESC, f.accepted_at DESC, f.accession DESC
    """, {"cik": filings[0]["cik"], "periods": [date.fromisoformat(f["report_end"]) for f in filings],
          "cutoff": cutoff}).fetchall()
    if not rows or rows[0]["accession"] not in reviewed:
        return {}
    accession = rows[0]["accession"]
    filing, values = reviewed[accession]
    row = rows[0]
    if (row["filed_on"], row["report_end"], row["filing_url"], row["form_type"]) != (
        date.fromisoformat(filing["filed_on"]), date.fromisoformat(filing["report_end"]),
        filing["filing_url"], filing["form_type"],
    ):
        return {}
    return {accession: (filing, values)}


def citation(label, item):
    return Citation(label=label, url=item["citation"], amount_usd=item["amount_usd"])


def published_report(note: PublishedDebtNote, cutoff):
    """The two pilot issuers use the same full-schedule and credit scope in the archive."""
    def amount(fact):
        return {"amount_usd": fact.amount_usd, "citation": fact.url}

    revolver = note.revolver
    buckets = [{"from_year": row.fiscal_year, "thereafter": row.thereafter, **amount(row)}
               for row in note.maturities.rows]
    drawn = revolver.drawn_at_year_end
    return {
        "evidence_version": note.review,
        "report_end": note.report_end, "filed_on": note.filed_on, "accession": note.accession,
        "filing_url": note.filing_url,
        "maturities": {"buckets": buckets, "reported_total": amount(note.maturities.reported_total),
                       "first_two_annual_buckets_usd": sum(row["amount_usd"] for row in buckets[:2])},
        "revolver": {
            "facilities": [
                {"name": facility.name, "commitment": amount(facility.commitment),
                 "reported_expiry_reached_by_cutoff": date.fromisoformat(facility.expiry.value) <= cutoff}
                for facility in revolver.facilities
            ],
            "drawn_at_report_end": amount(drawn),
            "nominal_undrawn_at_report_end_usd": sum(
                facility.commitment.amount_usd for facility in revolver.facilities
            ) - drawn.amount_usd,
        },
    }


def render_answer(topic, note):
    meta = {
        "topic": topic, "evidence_version": note.get("evidence_version", EVIDENCE_VERSION), "basis": note["report_end"],
        "filed_on": note["filed_on"], "accession": note["accession"], "filing_url": note["filing_url"],
    }
    if topic in {"maturities", "two_years"}:
        maturities = note["maturities"]
        buckets = maturities["buckets"]
        if topic == "two_years":
            first, second = buckets[:2]
            amount = maturities["first_two_annual_buckets_usd"]
            return Answer(**meta, status="answered", message=(
                f"The first two annual buckets after this fiscal year-end total ${amount:,} "
                f"({first['from_year']} and {second['from_year']}). The schedule covers disclosed long-term debt maturities."
            ), citations=[citation(str(row["from_year"]), row) for row in (first, second)])
        return Answer(**meta, status="answered", message=(
            f"The issuer reported ${maturities['reported_total']['amount_usd']:,} across its long-term debt maturity schedule."
        ), citations=[citation(f"{row['from_year']} onward" if row["thereafter"] else str(row["from_year"]), row)
                      for row in buckets] + [citation("Reported total", maturities["reported_total"])])

    revolver = note["revolver"]
    sources = [citation(f"{facility['name']} commitment", facility["commitment"]) for facility in revolver["facilities"]]
    sources.append(citation("Reported draws at year-end", revolver["drawn_at_report_end"]))
    if topic == "net_availability":
        return Answer(**meta, status="unavailable", message=(
            "The reviewed disclosure does not quantify net availability for these facilities. "
            "The sources show reported commitments and draws at year-end."
        ), citations=sources)
    message = (
        f"Nominal undrawn revolving commitments were ${revolver['nominal_undrawn_at_report_end_usd']:,} "
        "at fiscal year-end, calculated as disclosed commitments less reported draws. "
        "The facilities support commercial paper. Net availability was not quantified in the reviewed disclosure."
    )
    if any(facility["reported_expiry_reached_by_cutoff"] for facility in revolver["facilities"]):
        message += " At least one stated expiry had been reached by the cutoff. Renewal status is unverified."
    return Answer(**meta, status="answered", message=message, citations=sources)
