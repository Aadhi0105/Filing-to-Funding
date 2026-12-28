import Link from "next/link";
import { ArrowRight } from "lucide-react";
import type { ReactNode } from "react";

export function OverviewCompanyCard({ ticker, name, period, metrics, note, link }: {
  ticker: string;
  name: string;
  period: string;
  metrics: { label: string; value: ReactNode }[];
  note?: string | null;
  link?: { href: string; label: string };
}) {
  return <article className="panel cohort-card">
    <header>
      <span className="ticker">{ticker}</span>
      <h2>{name}</h2>
      <p>{period}</p>
    </header>
    {metrics.length > 0 && <dl>{metrics.map(({ label, value }) => <div key={label}>
      <dt>{label}</dt><dd>{value}</dd>
    </div>)}</dl>}
    {note && <p className="filing-detail">{note}</p>}
    {link && <Link className="view-link" href={link.href}>
      {link.label} <ArrowRight size={15} aria-hidden="true" />
    </Link>}
  </article>;
}
