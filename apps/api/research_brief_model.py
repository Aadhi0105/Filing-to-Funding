"""Optional model selection of verified highlights. The brief stays deterministic."""

import json
import os
from time import monotonic

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

GATEWAY_URL = "https://ai-gateway.vercel.sh/v1/chat/completions"
MAX_RESPONSE_BYTES = 8192


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[str] = Field(min_length=1, max_length=3)


def ordered_highlights(highlights, rows, opt_in):
    default = sorted(highlights, key=lambda item: item["kind"] != "change")[:3]
    if not opt_in:
        return default, "local"
    if not highlights:
        return default, "no_evidence"
    model = os.environ.get("FILING_BRIEF_MODEL")
    key = os.environ.get("AI_GATEWAY_API_KEY")
    if os.environ.get("FILING_BRIEF_MODEL_ENABLED") != "1" or not model or not key:
        return default, "model_unavailable"

    by_cik = {row["cik"]: row for row in rows}
    candidates = []
    for item in highlights:
        row = by_cik[item["cik"]]
        metric = row["current"]["metric"]
        # Model sees a bounded projection of published facts, with no account or workspace fields.
        candidates.append({**item, "ticker": row["current"]["company"]["ticker"], "metric": metric["metric"],
                           "value": str(metric["value"]), "unit": metric["unit"],
                           "delta": str(row["delta"]) if item["kind"] == "change" else None})
    lookup = {item["id"]: item for item in highlights}

    deadline = monotonic() + 4
    try:
        with httpx.Client(timeout=3, follow_redirects=False, trust_env=False) as client:
            with client.stream("POST", GATEWAY_URL, headers={"Authorization": f"Bearer {key}", "Accept-Encoding": "identity"}, json={
                "model": model,
                "messages": [
                    {"role": "system", "content": (
                        "Prioritize up to three supplied highlights for a financial research brief. "
                        'Return only a JSON object {"ids":["id from the list"]}. '
                        "Prefer meaningful comparable changes. Return no prose, amounts, links, or invented IDs."
                    )},
                    {"role": "user", "content": json.dumps(candidates, separators=(",", ":"))},
                ],
                "max_completion_tokens": 128,
            }) as response:
                response.raise_for_status()
                payload = bytearray()
                for chunk in response.iter_raw():
                    if monotonic() > deadline or len(payload) + len(chunk) > MAX_RESPONSE_BYTES:
                        return default, "model_fallback"
                    payload.extend(chunk)
        message = json.loads(payload)["choices"][0]["message"]["content"]
        selection = Selection.model_validate_json(message).ids
        if len(set(selection)) != len(selection) or any(item not in lookup for item in selection):
            return default, "model_fallback"
        return [lookup[item] for item in selection], "model_selected"
    except (httpx.HTTPError, ValidationError, ValueError, KeyError, IndexError, TypeError):
        return default, "model_fallback"
