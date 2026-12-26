import { timingSafeEqual } from "node:crypto";
import { activeAdmission, hostedAnalystPilot, workspaceEnabled } from "../../../../analyst-auth";
import { readBoundedBody } from "../../../../request-body";
import { activeAlertSnapshot, alertCatalogRolledBack, checkAlertSubscription } from "../../../alert-check";
import { alertTokenPattern, backgroundAlertConfig } from "../../../alert-delivery";
import { alertSubscription } from "../../../alerts-store";
import { datasetCatalog, publishedChanges } from "../../../research-data";

const snapshotIdPattern = /^[a-f0-9]{64}$/;
const versionPattern = /^v[0-9]{4,8}$/;
const responseHeaders = { "Cache-Control": "private, no-store" };

function result(status: number, body: object) {
  return Response.json(body, { status, headers: responseHeaders });
}

export async function POST(request: Request) {
  const configuration = backgroundAlertConfig();
  if (!workspaceEnabled(request.headers) || !configuration) {
    return result(404, { error: "Not available" });
  }
  const supplied = request.headers.get("x-filing-alert-token") ?? "";
  if (request.headers.has("origin") || !alertTokenPattern.test(supplied) ||
      !timingSafeEqual(Buffer.from(configuration.token, "hex"), Buffer.from(supplied, "hex"))) {
    return result(403, { error: "Forbidden" });
  }
  if (request.headers.get("content-type")?.split(";", 1)[0].trim().toLowerCase() !== "application/json") {
    return result(415, { error: "Expected JSON" });
  }

  let pin: { version: string; snapshotId: string } | undefined;
  try {
    const body = await readBoundedBody(request, 512);
    if (!body) return result(413, { error: "Request too large" });
    const parsed: unknown = JSON.parse(new TextDecoder().decode(body));
    if (!parsed || typeof parsed !== "object") return result(400, { error: "Expected a reviewed release identity or reconciliation request" });
    const fields = Object.keys(parsed);
    if (!(fields.length === 1 && "mode" in parsed && parsed.mode === "reconcile")) {
      if (fields.length !== 2 ||
          !("version" in parsed) || typeof parsed.version !== "string" || !versionPattern.test(parsed.version) ||
          !("snapshot_id" in parsed) || typeof parsed.snapshot_id !== "string" || !snapshotIdPattern.test(parsed.snapshot_id)) {
        return result(400, { error: "Expected a reviewed release identity or reconciliation request" });
      }
      pin = { version: parsed.version, snapshotId: parsed.snapshot_id };
    }
  } catch {
    return result(400, { error: "Expected a reviewed release identity or reconciliation request" });
  }

  try {
    const catalog = await datasetCatalog();
    const target = activeAlertSnapshot(catalog);
    if (alertCatalogRolledBack(catalog, target) ||
        (pin && (target.version !== pin.version || target.snapshot_id !== pin.snapshotId))) {
      return result(409, { error: "Release is not the latest active reviewed snapshot" });
    }

    const feeds = new Map<string, ReturnType<typeof publishedChanges>>();
    const loadChanges: typeof publishedChanges = (baseline, release) => {
      const key = `${baseline}:${release}`;
      const existing = feeds.get(key);
      if (existing) return existing;
      const feed = publishedChanges(baseline, release);
      feeds.set(key, feed);
      return feed;
    };

    const outcomes = await Promise.all(configuration.owners.map(async (owner) => {
      try {
        if (hostedAnalystPilot() && !await activeAdmission(owner)) return { status: "skipped" } as const;
        const subscription = await alertSubscription(owner);
        if (subscription?.delivery !== "on_publish") return { status: "skipped" } as const;
        return await checkAlertSubscription(owner, subscription, catalog, target, { loadChanges, background: true });
      } catch {
        return { status: "failed" } as const;
      }
    }));
    let advanced = 0, delivered = 0, skipped = 0, failed = 0, remaining = 0;
    for (const outcome of outcomes) {
      if (outcome.status === "advanced") {
        advanced++;
        delivered += outcome.count;
        if (outcome.remaining) remaining++;
      } else if (outcome.status === "changed" || outcome.status === "failed") {
        failed++;
      } else {
        skipped++;
      }
    }
    return result(failed ? 503 : 200, { version: target.version, advanced, delivered, skipped, failed, remaining });
  } catch {
    return result(503, { error: "Reviewed alert check unavailable" });
  }
}
