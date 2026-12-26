/** Use the verified day when quiet-day coverage extends a release, otherwise its published filing cutoff. */
export function coverageEnd(value?: { filing_cutoff: string; verified_through?: string | null }) {
  return value?.verified_through || value?.filing_cutoff || "";
}
