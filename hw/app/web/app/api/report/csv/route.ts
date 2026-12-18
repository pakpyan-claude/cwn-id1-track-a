/**
 * GET /api/report/csv?date=YYYY-MM-DD (FR-12 · G11 · reviewer only)
 * text/csv, header exactly `date,unit,total,ok,warn,alert,invalid,error,ok_rate`,
 * one line per unit with the same numbers as report-row.
 */
import { apiError, requireAction } from "@/lib/api";
import { loadReport } from "@/lib/report";
import { isDay, todayBangkok, toCsv } from "@/lib/rules";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(req: Request): Promise<Response> {
  const user = await requireAction(req, "viewReport");
  if (user instanceof Response) return user;
  const date = new URL(req.url).searchParams.get("date") || todayBangkok();
  if (!isDay(date)) return apiError(400, "BAD_DATE", "วันที่ต้องอยู่ในรูปแบบ YYYY-MM-DD");
  const csv = toCsv(await loadReport(date));
  return new Response(csv, {
    status: 200,
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="coolercheck-report-${date}.csv"`,
      "Cache-Control": "no-store",
    },
  });
}
