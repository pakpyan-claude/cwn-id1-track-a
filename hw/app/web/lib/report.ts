/**
 * Daily report data (G9 · G10 · G11), shared by /api/report, /api/report/csv
 * and the /report page. One row per unit (U1, U2 always present).
 * Day = submit date in Asia/Bangkok (items.created_at in [start, end) UTC).
 * Counts use the current status (after G8 overrides); unfinished items are not counted.
 */
import { pool } from "./pg";
import { bangkokDayRangeUtc, reportRow, type DailyCounts, type ReportRow } from "./rules";

export const REPORT_UNITS = ["U1", "U2"] as const;

export async function loadReport(day: string): Promise<ReportRow[]> {
  const { start, end } = bangkokDayRangeUtc(day);
  const r = await pool().query<{ unit: string; status: string; n: string }>(
    `SELECT unit, status, count(*) AS n
       FROM items
      WHERE created_at >= $1 AND created_at < $2
        AND state = 'DONE' AND status IS NOT NULL
      GROUP BY unit, status`,
    [start, end],
  );
  const byUnit = new Map<string, DailyCounts>();
  for (const u of REPORT_UNITS) byUnit.set(u, { ok: 0, warn: 0, alert: 0, invalid: 0, error: 0 });
  for (const row of r.rows) {
    let c = byUnit.get(row.unit);
    if (!c) {
      c = { ok: 0, warn: 0, alert: 0, invalid: 0, error: 0 };
      byUnit.set(row.unit, c);
    }
    const key = row.status.toLowerCase() as keyof DailyCounts;
    if (key in c) c[key] += Number(row.n);
  }
  return [...byUnit.keys()].sort().map((u) => reportRow(day, u, byUnit.get(u)!));
}
