/**
 * /results data (FR-09), shared by /api/results and the /results page.
 * Newest first, no paging. `unit` = null → all units (reviewer); a unit → that unit only (staff).
 * The image bytes are never selected.
 */
import { pool } from "./pg";

export interface ResultItem {
  id: number;
  batchId: number;
  itemNo: number;
  filename: string; // data-item
  unit: string; // data-unit
  urgent: boolean; // data-urgent
  state: "QUEUED" | "PROCESSING" | "DONE";
  status: string | null; // data-status (null until DONE)
  originalStatus: string | null; // data-original-status
  seq: number | null; // data-seq
  attempts: number; // data-attempts
  upstream: string | null; // data-upstream
  requestId: string | null; // data-request-id
  cola: number | null;
  fanta: number | null;
  sprite: number | null;
  total: number | null; // T
  lastError: string | null;
  createdAt: Date;
  finishedAt: Date | null;
  overridden: boolean;
  lastOverride: { oldStatus: string; newStatus: string; reason: string; reviewer: string; at: Date } | null;
}

export interface ResultsFilter {
  unit: string | null;
  status?: string | null;
  batchId?: number | null;
}

export async function loadResults(f: ResultsFilter): Promise<ResultItem[]> {
  const r = await pool().query(
    `SELECT i.id, i.batch_id, i.item_no, i.filename, i.unit, i.urgent, i.state, i.status,
            i.original_status, i.seq, i.attempts, i.upstream, i.request_id,
            i.cola, i.fanta, i.sprite, i.last_error, i.created_at, i.finished_at,
            lo.old_status AS o_old, lo.new_status AS o_new, lo.reason AS o_reason,
            lo.username AS o_by, lo.created_at AS o_at
       FROM items i
       LEFT JOIN LATERAL (
            SELECT o.old_status, o.new_status, o.reason, o.created_at, u.username
              FROM overrides o JOIN users u ON u.id = o.reviewer_id
             WHERE o.item_id = i.id
             ORDER BY o.created_at DESC, o.id DESC
             LIMIT 1) lo ON true
      WHERE ($1::text IS NULL OR i.unit = $1)
        AND ($2::text IS NULL OR i.status = $2)
        AND ($3::int IS NULL OR i.batch_id = $3)
      ORDER BY i.created_at DESC, i.id DESC`,
    [f.unit, f.status ?? null, f.batchId ?? null],
  );
  return r.rows.map((x) => {
    const done = x.cola !== null && x.fanta !== null && x.sprite !== null;
    return {
      id: Number(x.id),
      batchId: x.batch_id,
      itemNo: x.item_no,
      filename: x.filename,
      unit: x.unit,
      urgent: x.urgent,
      state: x.state,
      status: x.status,
      originalStatus: x.original_status ?? x.status,
      seq: x.seq,
      attempts: x.attempts,
      upstream: x.upstream,
      requestId: x.request_id,
      cola: x.cola,
      fanta: x.fanta,
      sprite: x.sprite,
      total: done ? x.cola + x.fanta + x.sprite : null,
      lastError: x.last_error,
      createdAt: x.created_at,
      finishedAt: x.finished_at,
      overridden: x.o_new !== null,
      lastOverride:
        x.o_new === null
          ? null
          : { oldStatus: x.o_old, newStatus: x.o_new, reason: x.o_reason, reviewer: x.o_by, at: x.o_at },
    };
  });
}
