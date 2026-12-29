import Link from "next/link";
import type { ReactNode } from "react";
import { AlertCircle, BarChart3, Database, FileText, GitCompareArrows, Landmark, LayoutDashboard, MessageSquareText, TrendingUp, LockKeyhole, Search, BookOpen, Globe2 } from "lucide-react";
import type { components } from "./api-types";
import { coverageEnd } from "./coverage";
import { analystWorkspaceEnabled, filingAssistantEnabled, japanPilotEnabled, polishedLayoutEnabled, publicResearchEnabled, sharedFilingsEnabled } from "./feature-flags";

const japanLink = ["/international/japan", "Japan Pilot", Globe2] as const;
const assistantLink = ["/filing-assistant", "Filing Assistant", MessageSquareText] as const;

const links = [
  ["/overview", "Overview", LayoutDashboard],
  ["/", "Company Explorer", BarChart3],
  ["/peers", "Peer Comparison", GitCompareArrows],
  ["/funding", "Funding Scenarios", TrendingUp],
  ["/data-quality", "Data Quality & Filing History", FileText],
] as const;

const researchLinks = [
  ["/research-tools", "Research Tools", Search],
  ["/research-briefs", "Research Briefs", BookOpen],
] as const;

const dateLabel = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" });
const checkedLabel = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeStyle: "short", timeZone: "America/New_York" });

function reviewNotice(refresh: components["schemas"]["RefreshStatus"]) {
  const filings = refresh.filings_awaiting_review || 0;
  const waiting = [];
  if (filings) waiting.push(`${filings} new ${filings === 1 ? "filing is" : "filings are"} awaiting review.`);
  if (refresh.treasury_available_through) waiting.push("New Treasury rates are awaiting review.");
  return waiting.length ? waiting.join(" ") : "New source data is awaiting review.";
}

/** States the limit of pages that have no Japan or UK data yet. */
export function UsOnlyNote() {
  return sharedFilingsEnabled && <p className="market-scope">
    This page covers U.S. companies only. Open Japan and UK companies in <Link href="/">Company Explorer</Link>.</p>;
}

export function Workspace({ children, route, version, query, catalog, snapshotLabel, hostedAnalyst, overviewQuery, explorerQuery, filingsQuery }: {
  hostedAnalyst?: boolean; overviewQuery?: string; explorerQuery?: string; filingsQuery?: string;
  children: ReactNode; route: string; version?: string; query?: string; snapshotLabel?: string; catalog?: components["schemas"]["DatasetList"] | null;
}) {
  const privateView = route === "/workspace";
  const active = catalog?.versions.find((entry) => entry.version === catalog.active_version);
  const archived = Boolean(version && active && version !== active.version);
  const refresh = catalog?.refresh;
  const notices = [];
  if (refresh?.publication_status === "failed") notices.push("The last publication attempt failed.");
  if (refresh?.source_status === "failed") notices.push("The last source check failed.");
  if (refresh?.source_status === "review_required") notices.push(reviewNotice(refresh));
  if (refresh?.coverage_outcome === "held" || refresh?.coverage_outcome === "corrected") {
    notices.push("Filing coverage is on hold until a filing change is reviewed.");
  }
  if (refresh?.source_status === "overdue" || refresh?.source_check_overdue) {
    notices.push("The next source check is overdue.");
  }
  if (refresh?.source_status === "unknown") notices.push("Source check status is unavailable.");
  if (active && refresh?.filing_coverage_stale) {
    notices.push(`SEC coverage ends ${dateLabel.format(new Date(coverageEnd(active)))}.`);
  }
  if (active && refresh?.treasury_coverage_stale) {
    notices.push(`Treasury coverage ends ${dateLabel.format(new Date(active.treasury_end))}.`);
  }
  // Only a routine review delay may be shortened. Funding Scenarios uses the rates, so it keeps the full notice.
  const routine = refresh?.source_status === "review_required" && !refresh.source_check_overdue && !refresh.filing_coverage_stale &&
    refresh.publication_status !== "failed" && refresh.coverage_outcome !== "held" && refresh.coverage_outcome !== "corrected";
  const shortNotice = polishedLayoutEnabled && routine && !archived && active?.verified_through && route !== "/funding" && !privateView;
  const status = <>
    {active && !archived && notices.length > 0 && <p className="refresh-notice">
      <AlertCircle size={18} aria-hidden="true" />
      <span><strong>Showing verified dataset {active.version}.</strong> {notices.join(" ")}</span>
    </p>}
    {active?.verified_through && !archived && <p className="coverage-line">
      SEC filings verified through {dateLabel.format(new Date(active.verified_through))}
      {" · "}Treasury rates through {dateLabel.format(new Date(active.treasury_end))}
      {refresh?.source_success_at && ` · Last checked ${checkedLabel.format(new Date(refresh.source_success_at))} New York`}
    </p>}
  </>;
  return <div className={polishedLayoutEnabled ? "workspace polished" : "workspace"}>
    <a className="skip" href="#main-content">Skip to content</a>
    <aside className="sidebar" aria-label="Workspace navigation">
      <Link className="brand" href={hostedAnalyst ? "https://filing-to-funding.vercel.app/overview" : `/overview${overviewQuery ?? query ?? ""}`}>
        <span className="brand-mark"><Landmark size={21} aria-hidden="true" /></span>
        <span>Filing-to-Funding</span>
      </Link>
      <nav>{hostedAnalyst ? <Link className="nav-link" href="https://filing-to-funding.vercel.app/overview">
        <LayoutDashboard size={18} aria-hidden="true" />Public demo
      </Link> : [...links, ...(publicResearchEnabled ? researchLinks : []), ...(japanPilotEnabled && !sharedFilingsEnabled ? [japanLink] : []), ...(filingAssistantEnabled ? [assistantLink] : [])].map(([href, name, Icon]) => <Link key={href}
        className={`nav-link${route === href ? " nav-current" : ""}`}
        href={href === japanLink[0] ? href : `${href}${(href === "/overview" ? overviewQuery ?? query : href === "/" ? explorerQuery ?? query : href === "/data-quality" ? filingsQuery ?? query : query) ?? ""}`} aria-current={route === href ? "page" : undefined}>
        <Icon size={18} aria-hidden="true" />{name}
      </Link>)}
      {(analystWorkspaceEnabled || hostedAnalyst) && <Link href="/workspace" prefetch={false}
        className={`nav-link${privateView ? " nav-current" : ""}`} aria-current={privateView ? "page" : undefined}>
        <LockKeyhole size={18} aria-hidden="true" />Private Workspace
      </Link>}</nav>
      <div className="sidebar-caption"><Database size={16} /><span>{hostedAnalyst ? "Private analyst pilot" : privateView ? "Local analyst workspace" : "Published research"}</span></div>
    </aside>
    <div className="right-pane">
      <header className="topbar">
        <span>{privateView ? "Analyst account" : "Research workspace"}</span>
        {!privateView && <span className="dataset-badge"><i />{snapshotLabel ?? (archived ? `Archived dataset ${version}` : version ? `Dataset ${version}` : "Local dataset")}</span>}
      </header>
      <main id="main-content" className="content">
        <div role="status">
          {shortNotice && active?.verified_through ? <details className="status-line">
            <summary>SEC filings verified through {dateLabel.format(new Date(active.verified_through))} · New data awaiting review
              {" "}<span>Details</span></summary>
            {status}
          </details> : status}
        </div>
        {children}
      </main>
    </div>
  </div>;
}
