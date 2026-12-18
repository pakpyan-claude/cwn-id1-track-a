/**
 * /results (FR-09 · DESIGN 7.4): every item newest first, no paging (≥ 300 rows),
 * reloads every 1 s until all listed items are final. staff → own unit · reviewer → all units + override.
 */
import { requirePage } from "../_lib/auth";
import { loadResults } from "@/lib/results";
import { can, isStatus, resultsUnitScope } from "@/lib/rules";
import { parseId } from "@/lib/api";
import ResultsTable, { type Row } from "./ResultsTable";

export const dynamic = "force-dynamic";

type SP = Promise<Record<string, string | string[] | undefined>>;
const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";

export default async function ResultsPage({ searchParams }: { searchParams: SP }) {
  const user = await requirePage("/results");
  const scope = resultsUnitScope(user);
  const sp = await searchParams;

  const wantUnit = one(sp.unit);
  const unit = scope === null && wantUnit ? wantUnit : (scope ?? null);
  const status = isStatus(one(sp.status)) ? one(sp.status) : "";
  const batchId = parseId(one(sp.batch));

  const items = await loadResults({ unit, status: status || null, batchId });
  const rows: Row[] = JSON.parse(JSON.stringify(items));

  const query = new URLSearchParams();
  if (scope === null && wantUnit) query.set("unit", wantUnit);
  if (status) query.set("status", status);
  if (batchId) query.set("batch", String(batchId));

  return (
    <>
      <h1>ผลการตรวจ{scope ? ` · หน่วยงาน ${scope}` : " · ทุกหน่วยงาน"}</h1>
      <ResultsTable
        initialRows={rows}
        query={query.toString()}
        canOverride={can(user.role, "override")}
        canPickUnit={scope === null}
        filter={{ unit: scope === null ? wantUnit : "", status, batch: batchId ? String(batchId) : "" }}
      />
    </>
  );
}
