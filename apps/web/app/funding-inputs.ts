/** Converts the typed percentage to the fraction the API expects, without rounding. Null when it is not a percentage from 0 to 100. */
export function shareFromPercent(typed: string): string | null {
  const text = typed.trim().replace(/\s*%$/, "");
  if (!/^(\d+\.?\d*|\.\d+)$/.test(text) || Number(text) > 100) return null;
  const [whole, decimals = ""] = text.split(".");
  const digits = whole.padStart(3, "0");
  const fraction = `${digits.slice(0, -2)}.${digits.slice(-2)}${decimals}`.replace(/^0+(?=\d)/, "").replace(/\.?0+$/, "");
  return fraction || "0";
}

/** Accepts plain digits or correctly placed thousands separators. Null for anything else. */
export function principalFromText(typed: string): string | null {
  const text = typed.trim().replace(/^\$/, "");
  return /^(\d+|\d{1,3}(,\d{3})+)(\.\d+)?$/.test(text) ? text.replaceAll(",", "") : null;
}

export function withSeparators(typed: string) {
  const plain = principalFromText(typed);
  if (plain === null) return typed;
  const [whole, decimals] = plain.split(".");
  return whole.replace(/\B(?=(\d{3})+$)/g, ",") + (decimals === undefined ? "" : `.${decimals}`);
}

/** Replaces the typed principal and percentage in a form with the values the API expects. Returns a message when one is invalid. */
export function readFundingForm(form: FormData): string | null {
  if (form.has("principal_usd")) {
    const principal = principalFromText(String(form.get("principal_usd")));
    if (principal === null) return "Enter the principal as a number, such as 100,000,000.";
    form.set("principal_usd", principal);
  }
  if (form.has("repricing_share")) {
    const share = shareFromPercent(String(form.get("repricing_share")));
    if (share === null) return "Enter the share repricing as a percentage from 0 to 100.";
    form.set("repricing_share", share);
  }
  return null;
}
