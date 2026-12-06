import { notFound } from "next/navigation";
import { PublicResearch } from "../public-research";
import { publicResearchEnabled } from "../feature-flags";

export const metadata = { title: "Research Tools | Filing-to-Funding" };

export default function ResearchTools() {
  if (!publicResearchEnabled) notFound();
  return <PublicResearch view="tools" />;
}
