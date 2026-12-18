/**
 * /report (FR-11 · G9 · G10 · G11 · DESIGN 7.4): opens on today in Asia/Bangkok.
 * report-date · report-row (1 per unit) · report-export-csv. reviewer only (G12).
 */
import { requirePage } from "../_lib/auth";
import { loadReport } from "@/lib/report";
import { isDay, todayBangkok, type ReportRow } from "@/lib/rules";
import ReportView from "./ReportView";

export const dynamic = "force-dynamic";

export default async function ReportPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  await requirePage("/report");
  const sp = await searchParams;
  const raw = Array.isArray(sp.date) ? sp.date[0] : sp.date;
  const date = raw && isDay(raw) ? raw : todayBangkok();
  const rows: ReportRow[] = await loadReport(date);
  return (
    <>
      <h1>รายงานรายวัน</h1>
      <ReportView initialDate={date} initialRows={rows} />
    </>
  );
}
