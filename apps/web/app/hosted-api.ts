import "server-only";

const providerResource = /^projects\/[0-9]+\/locations\/global\/workloadIdentityPools\/[a-z0-9-]+\/providers\/[a-z0-9-]+$/;
const serviceAccount = /^[a-z0-9-]+@[a-z0-9-]+\.iam\.gserviceaccount\.com$/;

let cached: { token: string; refreshAt: number } | undefined;
let pending: Promise<string> | undefined;

async function exchangeToken(subject: string, provider: string, account: string, audience: string) {
  const exchange = await fetch("https://sts.googleapis.com/v1/token", {
    method: "POST",
    body: new URLSearchParams({
      audience: `//iam.googleapis.com/${provider}`,
      grant_type: "urn:ietf:params:oauth:grant-type:token-exchange",
      requested_token_type: "urn:ietf:params:oauth:token-type:access_token",
      subject_token_type: "urn:ietf:params:oauth:token-type:jwt",
      scope: "https://www.googleapis.com/auth/cloud-platform",
      subject_token: subject,
    }),
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(5000),
  });
  if (!exchange.ok) throw new Error("Vercel identity exchange failed");
  const { access_token: access } = await exchange.json();
  if (typeof access !== "string") throw new Error("Missing exchange token");
  const identity = await fetch(
    `https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/${account}:generateIdToken`,
    {
      method: "POST",
      headers: { Authorization: `Bearer ${access}`, "Content-Type": "application/json" },
      body: JSON.stringify({ audience, includeEmail: true }),
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(5000),
    },
  );
  if (!identity.ok) throw new Error("Cloud Run identity request failed");
  const { token } = await identity.json();
  if (typeof token !== "string") throw new Error("Missing Cloud Run identity");
  // Google service account ID tokens last one hour.
  cached = { token, refreshAt: Date.now() + 50 * 60 * 1000 };
  return token;
}

function cloudIdentity(subject: string, provider: string, account: string, audience: string) {
  if (cached && cached.refreshAt > Date.now()) return Promise.resolve(cached.token);
  pending ??= exchangeToken(subject, provider, account, audience).finally(() => { pending = undefined; });
  return pending;
}

export function hostedApiConnection(subject: string | null) {
  const provider = process.env.FILING_GCP_WIF_PROVIDER ?? "";
  const account = process.env.FILING_GCP_INVOKER_ACCOUNT ?? "";
  const origin = process.env.FILING_API_ORIGIN ?? "";
  const environment = process.env.VERCEL_ENV;
  if ((environment !== "preview" && environment !== "production") || !subject || !providerResource.test(provider) ||
      !serviceAccount.test(account) || !/^https:\/\/[a-z0-9.-]+\.run\.app\/?$/.test(origin)) {
    return null;
  }

  const base = new URL(origin).origin;
  // A tagged preview reaches one revision, but Cloud Run still expects the service URL as the audience.
  const audience = environment === "preview" ? base.replace(/^(https:\/\/)[a-z0-9-]+?---/, "$1") : base;
  return { base, authorization: async () => "Bearer " + await cloudIdentity(subject, provider, account, audience) };
}
