"use client";
import { useCallback, useEffect, useRef, useState } from "react";

interface Row {
  date: string;
  unit: string;
  total: number;
  ok: number;
  warn: number;
  alert: number;
  invalid: number;
  error: number;
  okRate: string;
  alertColor: "red" | "none";
}

export default function ReportView({ initialDate, initialRows }: { initialDate: string; initialRows: Row[] }) {
  const [date, setDate] = useState(initialDate);
  const [rows, setRows] = useState<Row[]>(initialRows);
  const [error, setError] = useState<string | null>(null);
  const seq = useRef(0);

  const load = useCallback(async (d: string) => {
    const my = ++seq.current;
    try {
      const res = await fetch(`/api/report?date=${encodeURIComponent(d)}`, { cache: "no-store" });
      if (res.status === 403) {
        window.location.assign("/login");
        return;
      }
      const body = await res.json().catch(() => ({}));
      if (my !== seq.current) return; // a newer date was picked meanwhile
      if (!res.ok) {
        setError(body.error || `โหลดรายงานไม่สำเร็จ (HTTP ${res.status})`);
        return;
      }
      setRows(body.rows);
      setError(null);
    } catch {
      if (my === seq.current) setError("ติดต่อเซิร์ฟเวอร์ไม่ได้");
    }
  }, []);

  function pick(d: string) {
    setDate(d);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) return;
    window.history.replaceState(null, "", `/report?date=${d}`);
    load(d);
  }

  // Counts change while the day's items finish or get overridden.
  useEffect(() => {
    const t = setInterval(() => {
      if (/^\d{4}-\d{2}-\d{2}$/.test(date)) load(date);
    }, 5000);
    return () => clearInterval(t);
  }, [date, load]);

  const csvHref = `/api/report/csv?date=${encodeURIComponent(date)}`;

  return (
    <>
      <div className="toolbar">
        <label htmlFor="report-date">วันที่ (เวลาไทย)</label>
        <input
          id="report-date"
          type="date"
          value={date}
          onChange={(e) => pick(e.target.value)}
          data-testid="report-date"
        />
        <a className="primary" href={csvHref} download={`report-${date}.csv`} data-testid="report-export-csv">
          ส่งออก CSV
        </a>
      </div>
      {error && <div className="error">{error}</div>}
      <table className="grid">
        <thead>
          <tr>
            <th>หน่วยงาน</th>
            <th className="num">ทั้งหมด</th>
            <th className="num">OK</th>
            <th className="num">WARN</th>
            <th className="num">ALERT</th>
            <th className="num">INVALID</th>
            <th className="num">ERROR</th>
            <th className="num">อัตรา OK (%)</th>
            <th>แจ้งเตือน</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={r.unit}
              className={r.alertColor === "red" ? "alert-red" : undefined}
              data-testid="report-row"
              data-date={r.date}
              data-unit={r.unit}
              data-ok-rate={r.okRate}
              data-alert={r.alertColor}
              data-total={r.total}
              data-n-ok={r.ok}
              data-n-warn={r.warn}
              data-n-alert={r.alert}
              data-n-invalid={r.invalid}
              data-n-error={r.error}
            >
              <td>{r.unit}</td>
              <td className="num">{r.total}</td>
              <td className="num">{r.ok}</td>
              <td className="num">{r.warn}</td>
              <td className="num">{r.alert}</td>
              <td className="num">{r.invalid}</td>
              <td className="num">{r.error}</td>
              <td className="num">{r.okRate}</td>
              <td>{r.alertColor === "red" ? <span className="badge ALERT">แดง</span> : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
