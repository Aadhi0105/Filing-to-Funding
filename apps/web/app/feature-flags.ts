export const filingAssistantEnabled =
  process.env.NODE_ENV === "development" || process.env.NEXT_PUBLIC_FILING_ASSISTANT_ENABLED === "1";

export const analystWorkspaceEnabled = process.env.NEXT_PUBLIC_FILING_ANALYST_WORKSPACE === "1";
