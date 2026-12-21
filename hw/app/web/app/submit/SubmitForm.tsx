"use client";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

interface BatchSummary {
  id: number;
  unit: string;
  urgent: boolean;
  createdAt: string;
  submittedBy: string;
  total: number;
  done: number;
}

export default function SubmitForm() {
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // `busy` only disables the button after React re-renders; a second click in the same frame
  // still got through and created a duplicate batch. The ref blocks it synchronously.
  const inFlight = useRef(false);
  const [batches, setBatches] = useState<BatchSummary[]>([]);

  const loadBatches = useCallback(async () => {
    try {
      const res = await fetch("/api/batches", { cache: "no-store" });
      if (res.status === 403) {
        window.location.assign("/login");
        return;
      }
      if (res.ok) setBatches(((await res.json()) as { batches: BatchSummary[] }).batches);
    } catch {
      /* keep the last list */
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadBatches();
    const t = setInterval(loadBatches, 2000);
    return () => clearInterval(t);
  }, [loadBatches]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (inFlight.current) return;
    inFlight.current = true;
    const form = e.currentTarget;
    const input = form.elements.namedItem("files") as HTMLInputElement;
    const urgent = (form.elements.namedItem("urgent") as HTMLInputElement).checked;

    // Send exactly what was picked (0 files too) — the API decides G1 · G2 · G3 · G6.
    const fd = new FormData();
    for (const f of Array.from(input.files ?? [])) fd.append("files", f, f.name);
    fd.append("urgent", urgent ? "true" : "false");

    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      const res = await fetch("/api/batches", { method: "POST", body: fd, headers: { Accept: "application/json" } });
      const body = await res.json().catch(() => ({}) as Record<string, unknown>);
      if (res.status === 201 && body.ok) {
        setSuccess(String(body.message ?? `รับชุดแล้ว ${body.count} ภาพ`) + ` · ชุดที่ ${body.batchId}`);
        form.reset();
        loadBatches();
      } else {
        let msg = typeof body.error === "string" && body.error ? body.error : `ส่งงานไม่สำเร็จ (HTTP ${res.status})`;
        if (res.status === 429) {
          const ra = res.headers.get("Retry-After") ?? (body.retryAfter != null ? String(body.retryAfter) : null);
          if (ra && !msg.includes(ra)) msg += ` · ลองใหม่ใน ${ra} วินาที`;
        }
        if (res.status === 403) msg = body.error || "ไม่มีสิทธิ์ส่งงาน โปรดเข้าสู่ระบบใหม่";
        if (res.status === 413) msg = "ไฟล์รวมกันใหญ่เกินกว่าที่เซิร์ฟเวอร์รับได้";
        setError(msg);
      }
    } catch {
      setError("ติดต่อเซิร์ฟเวอร์ไม่ได้ โปรดลองใหม่");
    }
    inFlight.current = false;
    setBusy(false);
  }

  return (
    <>
      <form onSubmit={onSubmit} noValidate>
        <div className="form-row">
          <label htmlFor="submit-files">ภาพตู้แช่</label>
          <input
            id="submit-files"
            name="files"
            type="file"
            multiple
            accept=".jpg,.jpeg,.png"
            data-testid="submit-files"
          />
        </div>
        <div className="form-row inline">
          <input id="submit-urgent" name="urgent" type="checkbox" value="true" data-testid="submit-urgent" />
          <label htmlFor="submit-urgent">ชุดด่วน (ไม่เกิน 5 ภาพ)</label>
        </div>
        {error && (
          <div className="error" role="alert" data-testid="submit-error">
            {error}
          </div>
        )}
        {success && (
          <div className="success" role="status" data-testid="submit-success">
            {success} · <Link href="/results">ดูผล</Link>
          </div>
        )}
        <button type="submit" className="primary" disabled={busy} data-testid="submit-send">
          {busy ? "กำลังส่ง…" : "ส่งงาน"}
        </button>
      </form>

      <h2 style={{ fontSize: "1.1rem", marginTop: 28 }}>ชุดล่าสุดของหน่วยงาน</h2>
      {batches.length === 0 ? (
        <p className="muted">ยังไม่มีชุดที่ส่ง</p>
      ) : (
        <table className="grid">
          <thead>
            <tr>
              <th>ชุด</th>
              <th>เวลาส่ง</th>
              <th>ผู้ส่ง</th>
              <th>ประเภท</th>
              <th className="num">เสร็จ / ทั้งหมด</th>
            </tr>
          </thead>
          <tbody>
            {batches.map((b) => (
              <tr key={b.id} data-testid="batch-row" data-batch={b.id} data-urgent={String(b.urgent)}>
                <td>
                  <Link href={`/results?batch=${b.id}`}>#{b.id}</Link>
                </td>
                <td>{new Date(b.createdAt).toLocaleString("th-TH", { timeZone: "Asia/Bangkok" })}</td>
                <td>{b.submittedBy}</td>
                <td>{b.urgent ? <span className="badge urgent">ด่วน</span> : "ปกติ"}</td>
                <td className="num">
                  {b.done} / {b.total}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
