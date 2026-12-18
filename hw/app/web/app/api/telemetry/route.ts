/**
 * GET /api/telemetry (FR-13 · G12 admin only)
 * 200 {"pending", "queued":{urgent,normal}, "processing":{urgent,normal}, "paused",
 *      "upstreams":[{upstream,state:"up"|"down",count,lastResult,lastOkAt,lastFailAt}], "now"}
 */
import { json, requireAction } from "@/lib/api";
import { loadTelemetry } from "@/lib/telemetry";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(req: Request): Promise<Response> {
  const user = await requireAction(req, "viewTelemetry");
  if (user instanceof Response) return user;
  return json(await loadTelemetry());
}
