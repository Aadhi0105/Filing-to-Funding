export function hostedWorkspaceResearchEnabled() {
  return process.env.FILING_ANALYST_HOSTED === "1" && process.env.FILING_ANALYST_HOSTED_RESEARCH === "1";
}

export function hostedWorkspaceAlertsEnabled() {
  return hostedWorkspaceResearchEnabled() && process.env.FILING_ANALYST_HOSTED_ALERTS === "1";
}

export function workspaceAlertsEnabled() {
  return process.env.FILING_ANALYST_HOSTED !== "1" || hostedWorkspaceAlertsEnabled();
}

export function workspaceResearchEnabled() {
  return process.env.FILING_ANALYST_HOSTED !== "1" || hostedWorkspaceResearchEnabled();
}
