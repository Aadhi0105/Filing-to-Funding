import Link from "next/link";
import { headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { analystSession, hostedAnalystPilot, workspaceEnabled } from "../../analyst-auth";
import { peerMetrics } from "../../peer-settings";
import { Workspace } from "../../workspace";
import { canReceivePublicationAlerts } from "../alert-delivery";
import { AlertDeliveryPreferences, AlertPreferences, CheckAlerts, InboxControl } from "../alerts-forms";
import { alertInbox, alertSubscription } from "../alerts-store";
import { workspaceResearch } from "../workspace-research-store";
import { workspaceAlertsEnabled } from "../research-access";

export const metadata = { title: "Research Alerts | Filing-to-Funding", robots: "noindex, nofollow" };
export const dynamic = "force-dynamic";

export default async function ResearchAlerts() {
  const request = await headers();
  if (!workspaceEnabled(request) || !workspaceAlertsEnabled()) notFound();
  const session = await analystSession(request);
  if (!session) redirect("/workspace");
  const owner = session.user.id;
  const hosted = hostedAnalystPilot();
  const publicationAvailable = canReceivePublicationAlerts(owner);
  const evidenceOrigin = hosted ? "https://filing-to-funding.vercel.app" : "";
  const [current, { watchlists }, inbox] = await Promise.all([
    alertSubscription(owner), workspaceResearch(owner), alertInbox(owner),
  ]);
  return <Workspace route="/workspace" hostedAnalyst={hosted}>
    <header className="page-heading">
      <div><h1>Research alerts</h1><p>Follow reviewed filing and liquidity updates in your private inbox.</p></div>
      <Link className="text-button" href="/workspace">Back to private workspace</Link>
    </header>
    <div className="analyst-research-grid">
      <section className="panel analyst-research-card" aria-labelledby="alert-preferences">
        <header className="analyst-section-heading">
          <div><h2 id="alert-preferences">Alert preferences</h2>
            <p>{current ? `Alerts on · Checked through ${current.cursor_version}` : "Alerts are off."}</p>
          </div>
        </header>
        <p className="analyst-empty">New subscriptions and changes to what you follow start at the active reviewed snapshot.</p>
        <AlertPreferences key={current?.generation ?? "off"} watchlists={watchlists} current={current} />
        {current && <>
          <AlertDeliveryPreferences key={current.delivery} delivery={current.delivery} publicationAvailable={publicationAvailable} />
          <div className="analyst-item-actions"><InboxControl intent="disable" /></div>
        </>}
      </section>
      <section className="panel analyst-research-card" aria-labelledby="alert-inbox">
        <header className="analyst-section-heading">
          <div><h2 id="alert-inbox">Inbox</h2><p>{inbox.unread} unread · Up to 50 recent alerts</p></div>
        </header>
        <div className="analyst-item-actions">
          {current && <CheckAlerts onOpen={current.delivery === "on_open" || !publicationAvailable} />}
          {inbox.unread > 0 && <InboxControl intent="read" />}
        </div>
        {inbox.rows.length ? <ul className="analyst-saved-list">{inbox.rows.map((item) => {
          const event = item.payload;
          return <li key={event.key}>
            <h3>{event.ticker} · {event.kind === "filing" ? event.form_type : peerMetrics[event.metric]}{item.read ? "" : " · New"}</h3>
            {event.kind === "filing" ? <>
              <p>Filed {event.filed_on} · First published to this feed in {item.to_version}</p>
              {/^https:\/\/www\.sec\.gov\/Archives\//i.test(event.filing_url) &&
                <a className="text-button" href={event.filing_url} target="_blank" rel="noreferrer">SEC filing {event.accession}</a>}
            </> : <>
              <p>Quarter ended {event.period_end} · {event.before} → {event.after} {event.unit}</p>
              <p>{item.from_version} → {item.to_version} · Filing evidence {event.source_accessions.join(", ")}</p>
              <Link className="text-button" href={`${evidenceOrigin}/?${new URLSearchParams({
                mode: "platform_snapshot", dataset_version: item.to_version, company: event.cik,
                duration: "quarter", period: `${event.fiscal_year}-${event.quarter}`,
              })}`}>Open verified company evidence</Link>
            </>}
          </li>;
        })}</ul> : <p className="analyst-empty">No alerts yet.</p>}
      </section>
    </div>
  </Workspace>;
}
