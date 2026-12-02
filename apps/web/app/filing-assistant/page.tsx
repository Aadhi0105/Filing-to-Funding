import { notFound } from "next/navigation";
import { filingAssistantEnabled } from "../feature-flags";
import { ResearchWorkspace } from "../research-workspace";

export const metadata = { title: "Filing Assistant | Filing-to-Funding" };

export default function Page() {
  if (!filingAssistantEnabled) notFound();
  return <ResearchWorkspace page="filing-assistant" />;
}
