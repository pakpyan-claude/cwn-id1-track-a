/**
 * Telemetry data (FR-13), shared by /api/telemetry and the /telemetry page.
 *   pending  = normal items QUEUED + PROCESSING (same P as G6) → telemetry-pending
 *   upstream = one row per upstream_stats row → upstream-row
 *     state "down" when its last request failed, or it had no success in the last
 *     30 s while another upstream did (DESIGN 7.4); otherwise "up".
 */
import { pool } from "./pg";

export interface UpstreamRow {
  upstream: string;
  state: "up" | "down";
  count: number;
  lastResult: "ok" | "fail" | null;
  lastOkAt: Date | null;
  lastFailAt: Date | null;
}

export interface Telemetry {
  pending: number;
  queued: { urgent: number; normal: number };
  processing: { urgent: number; normal: number };
  paused: boolean;
  upstreams: UpstreamRow[];
  now: Date;
}

export const UPSTREAM_STALE_SECONDS = 30;

export async function loadTelemetry(): Promise<Telemetry> {
  const db = pool();
  const [q, d, u] = await Promise.all([
    db.query<{ state: string; urgent: boolean; n: string }>(
      `SELECT state, urgent, count(*) AS n FROM items
        WHERE state IN ('QUEUED','PROCESSING') GROUP BY state, urgent`,
    ),
    db.query<{ paused: boolean; now: Date }>(`SELECT paused, now() AS now FROM dispatcher_state WHERE id = 1`),
    db.query<{
      upstream: string;
      count: number;
      last_result: "ok" | "fail" | null;
      last_ok_at: Date | null;
      last_fail_at: Date | null;
      recent_ok: boolean;
      other_recent_ok: boolean;
    }>(
      `SELECT s.upstream, s.count, s.last_result, s.last_ok_at, s.last_fail_at,
              (s.last_ok_at IS NOT NULL AND s.last_ok_at > now() - make_interval(secs => $1)) AS recent_ok,
              EXISTS (SELECT 1 FROM upstream_stats o
                       WHERE o.upstream <> s.upstream
                         AND o.last_ok_at > now() - make_interval(secs => $1)) AS other_recent_ok
         FROM upstream_stats s
        ORDER BY s.upstream`,
      [UPSTREAM_STALE_SECONDS],
    ),
  ]);
  const queued = { urgent: 0, normal: 0 };
  const processing = { urgent: 0, normal: 0 };
  for (const r of q.rows) {
    const bucket = r.state === "QUEUED" ? queued : processing;
    bucket[r.urgent ? "urgent" : "normal"] += Number(r.n);
  }
  return {
    pending: queued.normal + processing.normal,
    queued,
    processing,
    paused: d.rows[0]?.paused ?? false,
    now: d.rows[0]?.now ?? new Date(),
    upstreams: u.rows.map((r) => ({
      upstream: r.upstream,
      state: r.last_result === "fail" || (!r.recent_ok && r.other_recent_ok) ? "down" : "up",
      count: r.count,
      lastResult: r.last_result,
      lastOkAt: r.last_ok_at,
      lastFailAt: r.last_fail_at,
    })),
  };
}
