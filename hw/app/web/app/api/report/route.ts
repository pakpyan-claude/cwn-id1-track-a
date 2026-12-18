/**
 * GET /api/report?date=YYYY-MM-DD (FR-11 · G9 · G10 · G12 reviewer only)
 *   date defaults to today in Asia/Bangkok.
 * 200 {"date","rows":[{date,unit,total,ok,warn,alert,invalid,error,okRate,alertColor}]}
 *   okRate is "60.0" / "6.3" / "NA" (→ data-ok-rate) · alertColor "red" | "none" (→ data-alert)
 */
import { apiError, json, requireAction } from "@/lib/api";
import { loadReport } from "@/lib/report";
import { isDay, todayBangkok } from "@/lib/rules";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(req: Request): Promise<Response> {
  const user = await requireAction(req, "viewReport");
  if (user instanceof Response) return user;
  const date = new URL(req.url).searchParams.get("date") || todayBangkok();
  if (!isDay(date)) return apiError(400, "BAD_DATE", "วันที่ต้องอยู่ในรูปแบบ YYYY-MM-DD");
  return json({ date, rows: await loadReport(date) });
}
