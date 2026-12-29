"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ExternalLink } from "lucide-react";
import { Button } from "../components/ui/button";
import type { components } from "./api-types";
import { polishedLayoutEnabled } from "./feature-flags";

type Question = components["schemas"]["AssistantQuestion"];
type Answer = components["schemas"]["AssistantResponse"];

const examples = [
  ["Two-year maturities", "How much debt comes due in the next two years?"],
  ["Full maturity schedule", "What is the reported debt maturity schedule?"],
  ["Undrawn revolver", "How much of the revolving credit was undrawn at year-end?"],
  ["Net availability", "How much revolving credit was available to draw?"],
] as const;
const dollars = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const date = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" });
const formatDate = (value: string) => date.format(new Date(value));

export function FilingAssistantForm({ query }: { query: string }) {
  const [ticker, setTicker] = useState<Question["ticker"]>("ITW");
  const [question, setQuestion] = useState<string>(examples[0][1]);
  const [useModel, setUseModel] = useState(false);
  const [answer, setAnswer] = useState<Answer>();
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const activeRequest = useRef<AbortController | null>(null);

  useEffect(() => () => activeRequest.current?.abort(), []);

  function changeQuestion(text: string) {
    setQuestion(text);
    setAnswer(undefined);
    setError("");
  }

  async function ask(text: string, model: boolean) {
    activeRequest.current?.abort();
    const controller = new AbortController();
    activeRequest.current = controller;
    setPending(true);
    setAnswer(undefined);
    setError("");
    try {
      const body: Question = { ticker, question: text, use_model: model };
      const response = await fetch(`/api/v1/filing-assistant?${query}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body), signal: controller.signal, cache: "no-store",
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(typeof data.detail === "string" ? data.detail : "Check the selected date and question.");
      }
      if (!controller.signal.aborted) setAnswer(data);
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(failure instanceof Error ? failure.message : "The filing assistant is unavailable.");
      }
    } finally {
      if (!controller.signal.aborted) setPending(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void ask(question, useModel);
  }

  return <>
    <form className="panel research-body assistant-form" onSubmit={submit} aria-label="Ask about a filing">
      <div className="field">
        <label htmlFor="assistant-issuer">Company</label>
        <select id="assistant-issuer" value={ticker} disabled={pending} onChange={(event) => {
          setTicker(event.target.value as Question["ticker"]);
          setAnswer(undefined);
          setError("");
        }}>
          <option value="ITW">ITW — Illinois Tool Works</option>
          <option value="DOV">DOV — Dover</option>
        </select>
      </div>
      <div className="field">
        <label htmlFor="assistant-question">Question</label>
        <input id="assistant-question" type="text" value={question} required maxLength={240}
          disabled={pending} onChange={(event) => changeQuestion(event.target.value)} />
      </div>
      <div className="assistant-examples" role="group" aria-label="Example questions">
        {examples.map(([label, text]) => <Button type="button" variant="outline" key={label}
          disabled={pending} onClick={() => changeQuestion(text)}>{label}</Button>)}
      </div>
      {process.env.NEXT_PUBLIC_FILING_ASSISTANT_MODEL_ENABLED === "1" &&
        <label className="assistant-model">
          <input type="checkbox" checked={useModel} disabled={pending}
            onChange={(event) => setUseModel(event.target.checked)} />
          Use Vercel AI Gateway to match an unfamiliar question. The question text may be sent to the model.
        </label>}
      <Button variant={polishedLayoutEnabled ? "primary" : "outline"} disabled={pending || !question.trim()} type="submit">Ask the filing assistant</Button>
    </form>
    {pending && <p className="panel notice research-section" role="status">Checking reviewed filings…</p>}
    {error && <p className="panel notice error research-section" role="alert">{error}</p>}
    {answer && <section className="panel research-body research-section assistant-answer" aria-label="Filing answer" role="status">
      <h2>{answer.status === "answered" ? "Filing answer" : answer.status === "confirm_topic" ? "Confirm the question" : "Answer unavailable"}</h2>
      {answer.basis && answer.filed_on && <p className="filing-detail">
        {ticker} · Year ended {formatDate(answer.basis)} · Filed {formatDate(answer.filed_on)} · Dataset {answer.context.dataset_version}
      </p>}
      <p>{answer.message}</p>
      {answer.suggested_question && <Button type="button" variant="outline" onClick={() => {
        const suggestion = answer.suggested_question;
        if (suggestion) {
          changeQuestion(suggestion);
          void ask(suggestion, false);
        }
      }}>{answer.suggested_question}</Button>}
      {answer.citations && answer.citations.length > 0 && <ul className="assistant-citations">
        {answer.citations.map((source) => <li key={source.url}>
          <a className="view-link" href={source.url} target="_blank" rel="noreferrer">
            {source.label} <ExternalLink size={13} aria-hidden="true" />
          </a>
          <span>{dollars.format(source.amount_usd)}</span>
        </li>)}
      </ul>}
      {answer.filing_url && <p className="filing-detail">
        <a className="view-link" href={answer.filing_url} target="_blank" rel="noreferrer">
          SEC 10-K {answer.accession} <ExternalLink size={13} aria-hidden="true" />
        </a>
      </p>}
    </section>}
  </>;
}
