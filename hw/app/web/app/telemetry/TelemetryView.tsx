"use client";
import { useEffect, useState } from "react";

export interface TelemetryData {
  pending: number;
  queued: { urgent: number; normal: number };
  processing: { urgent: number; normal: number };
  paused: boolean;
  upstreams: {
    upstream: string;
    state: "up" | "down";
    count: number;
    lastResult: "ok" | "fail" | null;
    lastOkAt: string | null;
    lastFailAt: string | null;
  }[];
  now: string;
}

const fmt = (s: string | null) => (s ? new Date(s).toISOString().replace("T", " ").slice(0, 19) + " UTC" : "—");

export default function TelemetryView({ initial }: { initial: TelemetryData }) {
  const [t, setT] = useState<TelemetryData>(initial);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    const loop = async () => {
      try {
        const res = await fetch("/api/telemetry", { cache: "no-store" });
        if (res.status === 403) {
          window.location.assign("/login");
          return;
        }
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const body = (await res.json()) as TelemetryData;
        if (!stopped) {
          setT(body);
          setError(null);
        }
      } catch (e) {
        if (!stopped) setError(`โหลดสถานะไม่สำเร็จ (${(e as Error).message})`);
      }
      if (!stopped) timer = setTimeout(loop, 1000);
    };
    timer = setTimeout(loop, 1000);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, []);

  return (
    <>
      {error && <div className="error">{error}</div>}
      <div className="card">
        <div className="muted">รายการปกติที่ค้าง (QUEUED + PROCESSING)</div>
        <div className="stat" data-testid="telemetry-pending" data-value={t.pending}>
          {t.pending}
        </div>
        <div className="muted" data-testid="telemetry-detail" data-paused={t.paused ? "true" : "false"}>
          รอคิว: ปกติ {t.queued.normal} · ด่วน {t.queued.urgent} · กำลังประมวลผล: ปกติ {t.processing.normal} · ด่วน{" "}
          {t.processing.urgent} · Dispatcher {t.paused ? "หยุดอยู่" : "ทำงาน"} · {fmt(t.now)}
        </div>
      </div>
      <table className="grid">
        <thead>
          <tr>
            <th>upstream</th>
            <th>สถานะ</th>
            <th className="num">จำนวนคำขอ</th>
            <th>ผลล่าสุด</th>
            <th>สำเร็จล่าสุด</th>
            <th>ล้มเหลวล่าสุด</th>
          </tr>
        </thead>
        <tbody>
          {t.upstreams.map((u) => (
            <tr key={u.upstream} data-testid="upstream-row" data-upstream={u.upstream} data-state={u.state} data-count={u.count}>
              <td>{u.upstream}</td>
              <td>
                <span className={`badge ${u.state}`}>{u.state}</span>
              </td>
              <td className="num">{u.count}</td>
              <td>{u.lastResult ?? "—"}</td>
              <td>{fmt(u.lastOkAt)}</td>
              <td>{fmt(u.lastFailAt)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {t.upstreams.length === 0 && <p className="muted">ยังไม่มีคำขอไป upstream</p>}
    </>
  );
}
