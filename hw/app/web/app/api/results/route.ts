/**
 * GET /api/results (FR-09 · G12)
 *   staff → items of their own unit · reviewer → all units (optional ?unit=U1|U2) · admin/none → 403
 *   optional ?status=OK|WARN|ALERT|INVALID|ERROR (US-25) · ?batch=<id>
 * 200 {"items":[ResultItem…], "allFinal": boolean} — newest first, no paging.
 * `allFinal` = every listed item has a final status; pages poll every 1 s until it is true.
 */
import { apiError, json, parseId, requireAction } from "@/lib/api";
import { loadResults } from "@/lib/results";
import { isStatus, resultsUnitScope } from "@/lib/rules";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(req: Request): Promise<Response> {
  const user = await requireAction(req, "viewResults");
  if (user instanceof Response) return user;
  const scope = resultsUnitScope(user);
  if (scope === undefined) return apiError(403, "FORBIDDEN", "ไม่มีสิทธิ์ดูผล");

  const q = new URL(req.url).searchParams;
  let unit: string | null = scope;
  const wantUnit = q.get("unit");
  if (wantUnit) {
    if (scope !== null && wantUnit !== scope) return apiError(403, "FORBIDDEN", "ดูได้เฉพาะผลของหน่วยงานตัวเอง");
    unit = wantUnit;
  }
  const status = q.get("status");
  if (status && !isStatus(status)) return apiError(400, "BAD_STATUS", "status ไม่ถูกต้อง");
  const batchRaw = q.get("batch");
  const batchId = batchRaw ? parseId(batchRaw) : null;
  if (batchRaw && batchId === null) return apiError(400, "BAD_BATCH", "batch ไม่ถูกต้อง");

  const items = await loadResults({ unit, status, batchId });
  return json({ items, allFinal: items.every((i) => i.state === "DONE") });
}
