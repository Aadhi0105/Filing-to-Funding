export const peerMetrics = {
  free_cash_flow: "Free cash flow",
  working_capital: "Working capital",
  current_ratio: "Current ratio",
} as const;

export const peerDurations = {
  quarter: "Quarter",
  annual: "Fiscal year",
  ttm: "Trailing twelve months",
} as const;

export type PeerMetric = keyof typeof peerMetrics;
export type PeerDuration = keyof typeof peerDurations;
