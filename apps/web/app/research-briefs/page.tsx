import { notFound } from "next/navigation";
import { PublicResearch } from "../public-research";
import { publicResearchEnabled } from "../feature-flags";

export const metadata = { title: "Research Briefs | Filing-to-Funding" };

export default function ResearchBriefs() {
  if (!publicResearchEnabled) notFound();
  return <PublicResearch view="briefs" />;
}
