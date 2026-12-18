"use client";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

export interface Row {
  id: number;
  batchId: number;
  itemNo: number;
  filename: string;
  unit: string;
  urgent: boolean;
  state: "QUEUED" | "PROCESSING" | "DONE";
  status: string | null;
  originalStatus: string | null;
  seq: number | null;
  attempts: number;
  upstream: string | null;
  requestId: string | null;
  cola: number | null;
  fanta: number | null;
  sprite: number | null;
  total: number | null;
  lastError: string | null;
  createdAt: string;
  finishedAt: string | null;
  overridden: boolean;
  lastOverride: { oldStatus: string; newStatus: string; reason: string; reviewer: string; at: string } | null;
}

const FAST_MS = 1000; // DESIGN 7.4: every 1 s until every listed item is final
const IDLE_MS = 5000; // afterwards keep picking up new batches, slower
const OVERRIDE_TO = ["OK", "WARN", "ALERT", "INVALID"] as const;

interface Props {
  initialRows: Row[];
  query: string;
  canOverride: boolean;
  canPickUnit: boolean;
  filter: { unit: string; status: string; batch: string };
}

const isFinal = (r: Row) => r.state === "DONE";

export default function ResultsTable({ initialRows, query, canOverride, canPickUnit, filter }: Props) {
  const [rows, setRows] = useState<Row[]>(initialRows);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [updatedAt, setUpdatedAt] = useState<number | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const refresh = useCallback(async (): Promise<boolean> => {
    try {
      const res = await fetch(`/api/results${query ? `?${query}` : ""}`, { cache: "no-store" });
      if (res.status === 403) {
        window.location.assign("/login");
        return true;
      }
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const body = (await res.json()) as { items: Row[]; allFinal: boolean };
      setRows(body.items);
      setLoadError(null);
      setUpdatedAt(Date.now());
      return body.allFinal;
    } catch (e) {
      setLoadError(`โหลดผลไม่สำเร็จ (${(e as Error).message}) จะลองใหม่อัตโนมัติ`);
      return false;
    }
  }, [query]);

  useEffect(() => {
    let stopped = false;
    const loop = async () => {
      const allFinal = await refresh();
      if (!stopped) timer.current = setTimeout(loop, allFinal ? IDLE_MS : FAST_MS);
    };
    timer.current = setTimeout(loop, initialRows.every(isFinal) ? IDLE_MS : FAST_MS);
    return () => {
      stopped = true;
      if (timer.current) clearTimeout(timer.current);
    };
  }, [refresh, initialRows]);

  const [target, setTarget] = useState<Row | null>(null);
  const pending = rows.filter((r) => !isFinal(r)).length;

  return (
    <>
      <form className="toolbar" method="get" action="/results">
        {canPickUnit && (
          <select name="unit" defaultValue={filter.unit} aria-label="หน่วยงาน">
            <option value="">ทุกหน่วยงาน</option>
            <option value="U1">U1</option>
            <option value="U2">U2</option>
          </select>
        )}
        <select name="status" defaultValue={filter.status} aria-label="สถานะ">
          <option value="">ทุกสถานะ</option>
          {["OK", "WARN", "ALERT", "INVALID", "ERROR"].map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        {filter.batch && <input type="hidden" name="batch" value={filter.batch} />}
        <button type="submit" className="secondary">
          กรอง
        </button>
        <span className="muted" data-testid="results-summary" data-count={rows.length} data-pending={pending}>
          {rows.length} รายการ · รอผล {pending}
          {filter.batch && ` · ชุด #${filter.batch}`}
          {updatedAt && ` · อัปเดต ${new Date(updatedAt).toLocaleTimeString("th-TH")}`}
        </span>
      </form>
      {loadError && <div className="error">{loadError}</div>}

      <div style={{ overflowX: "auto" }}>
        <table className="grid">
          <thead>
            <tr>
              <th>ไฟล์</th>
              <th>หน่วยงาน</th>
              <th>ประเภท</th>
              <th>สถานะ</th>
              <th>สถานะเดิม</th>
              <th className="num">cola</th>
              <th className="num">fanta</th>
              <th className="num">sprite</th>
              <th className="num">T</th>
              <th className="num">seq</th>
              <th className="num">ครั้งที่ส่ง</th>
              <th>upstream</th>
              <th>request id</th>
              <th>ส่งเมื่อ</th>
              {canOverride && <th></th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const shown = r.status ?? r.state;
              return (
                <tr
                  key={r.id}
                  data-testid="result-row"
                  data-id={r.id}
                  data-batch={r.batchId}
                  data-item={r.filename}
                  data-unit={r.unit}
                  data-urgent={r.urgent ? "true" : "false"}
                  data-status={shown}
                  data-original-status={r.originalStatus ?? ""}
                  data-seq={r.seq ?? ""}
                  data-attempts={r.attempts}
                  data-upstream={r.upstream ?? ""}
                  data-request-id={r.requestId ?? ""}
                  data-state={r.state}
                  data-overridden={r.overridden ? "true" : "false"}
                >
                  <td title={r.lastError ?? undefined}>{r.filename}</td>
                  <td>{r.unit}</td>
                  <td>{r.urgent ? <span className="badge urgent">ด่วน</span> : "ปกติ"}</td>
                  <td>
                    <span className={`badge ${shown}`}>{shown}</span>
                    {r.overridden && r.lastOverride && (
                      <span className="muted" title={`${r.lastOverride.reviewer}: ${r.lastOverride.reason}`}>
                        {" "}
                        (แก้โดย {r.lastOverride.reviewer})
                      </span>
                    )}
                  </td>
                  <td>{r.originalStatus ?? ""}</td>
                  <td className="num" data-col="cola">{r.cola ?? ""}</td>
                  <td className="num" data-col="fanta">{r.fanta ?? ""}</td>
                  <td className="num" data-col="sprite">{r.sprite ?? ""}</td>
                  <td className="num" data-col="total">{r.total ?? ""}</td>
                  <td className="num">{r.seq ?? ""}</td>
                  <td className="num">{r.attempts}</td>
                  <td>{r.upstream ?? ""}</td>
                  <td>
                    <code>{r.requestId ?? ""}</code>
                  </td>
                  <td>{new Date(r.createdAt).toLocaleString("th-TH", { timeZone: "Asia/Bangkok" })}</td>
                  {canOverride && (
                    <td>
                      <button type="button" className="secondary" data-testid="override-open" onClick={() => setTarget(r)}>
                        แก้ผล
                      </button>
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {rows.length === 0 && <p className="muted">ยังไม่มีรายการ</p>}

      {canOverride && target && (
        <OverrideDialog
          row={target}
          onClose={() => setTarget(null)}
          onDone={() => {
            setTarget(null);
            refresh();
          }}
        />
      )}
    </>
  );
}

function OverrideDialog({ row, onClose, onDone }: { row: Row; onClose: () => void; onDone: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
  }, []);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`/api/items/${row.id}/override`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ status: String(f.get("status") ?? ""), reason: String(f.get("reason") ?? "") }),
      });
      const body = await res.json().catch(() => ({}) as Record<string, unknown>);
      if (res.ok && body.ok) {
        ref.current?.close();
        onDone();
        return;
      }
      setError(typeof body.error === "string" && body.error ? body.error : `แก้ผลไม่สำเร็จ (HTTP ${res.status})`);
    } catch {
      setError("ติดต่อเซิร์ฟเวอร์ไม่ได้ โปรดลองใหม่");
    }
    setBusy(false);
  }

  const current = row.status ?? "";
  return (
    <dialog ref={ref} data-testid="override-dialog" data-item={row.filename} onClose={onClose} onCancel={onClose}>
      <h2 style={{ fontSize: "1.1rem", marginTop: 0 }}>แก้ผล · {row.filename}</h2>
      <p className="muted">
        สถานะปัจจุบัน {current || row.state} · สถานะเดิมของระบบ {row.originalStatus ?? "—"}
      </p>
      <form onSubmit={onSubmit} noValidate>
        <div className="form-row">
          <label htmlFor="override-status">สถานะใหม่</label>
          <select
            id="override-status"
            name="status"
            data-testid="override-status"
            defaultValue={OVERRIDE_TO.includes(current as (typeof OVERRIDE_TO)[number]) ? current : "OK"}
          >
            {OVERRIDE_TO.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </div>
        <div className="form-row">
          <label htmlFor="override-reason">เหตุผล (อย่างน้อย 10 ตัวอักษร)</label>
          <textarea id="override-reason" name="reason" data-testid="override-reason" />
        </div>
        {error && (
          <div className="error" role="alert" data-testid="override-error">
            {error}
          </div>
        )}
        <div className="toolbar">
          <button type="submit" className="primary" disabled={busy} data-testid="override-submit">
            {busy ? "กำลังบันทึก…" : "บันทึก"}
          </button>
          <button type="button" className="secondary" data-testid="override-cancel" onClick={() => ref.current?.close()}>
            ยกเลิก
          </button>
        </div>
      </form>
    </dialog>
  );
}
