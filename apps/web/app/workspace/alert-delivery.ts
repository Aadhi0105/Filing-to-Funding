import "server-only";

import { workspaceAlertsEnabled } from "./research-access";

const ownerPattern = /^[a-zA-Z0-9_-]{1,128}$/;
export const alertTokenPattern = /^[a-f0-9]{64}$/;

export function backgroundAlertConfig() {
  const token = process.env.FILING_ANALYST_BACKGROUND_TOKEN ?? "";
  const owners = (process.env.FILING_ANALYST_BACKGROUND_OWNERS ?? "").split(",");
  if (process.env.VERCEL || !workspaceAlertsEnabled() || !alertTokenPattern.test(token) ||
      owners.length > 3 || !owners.every((owner) => ownerPattern.test(owner)) ||
      new Set(owners).size !== owners.length) return undefined;
  return { token, owners };
}

export function canReceivePublicationAlerts(owner: string) {
  return backgroundAlertConfig()?.owners.includes(owner) ?? false;
}
