/**
 * CoolerCheck Outbox admission + Dispatcher (hw/docs/DESIGN.md §6 · FR-03 · FR-05–FR-07).
 *
 *   admitBatch()       POST /api/batches: G1–G3 (validateBatch) then G6 under
 *                      pg_advisory_xact_lock(6006), then INSERT batch + items (QUEUED).
 *                      201 · 400 · 429 + Retry-After.
 *   startDispatcher()  N workers (DISPATCHER_WORKERS, default 8) in the web process.
 *                      Each worker claims one item per G4 (dispatcher_state FOR UPDATE +
 *                      items FOR UPDATE SKIP LOCKED), calls NGINX, and retries per G5.
 *
 * The rules themselves (pickGroup, afterFailure, checkCapacity, statusOf, ...) live in
 * ./rules and are only called from here, so BUG_MODE (BUG-3 in checkCapacity) applies.
 *
 * Start it once per server process, e.g. in web/instrumentation.ts:
 *   export async function register() {
 *     if (process.env.NEXT_RUNTIME === "nodejs") {
 *       const { startDispatcher } = await import("./lib/dispatcher");
 *       startDispatcher();
 *     }
 *   }
 *
 * Env: DATABASE_URL · AI_BASE_URL (default http://nginx:8080) · AI_API_KEY ·
 *      AI_MODEL (default "trained") · DISPATCHER_WORKERS (default 8, 0 = off) · PG_POOL_MAX
 */

import pg from "pg";
import type { Pool, PoolClient } from "pg";
import {
  ATTEMPT_TIMEOUT_MS,
  MAX_ATTEMPTS,
  RETRY_DELAY_MS,
  afterFailure,
  checkCapacity,
  countAnswer,
  parsePrediction,
  pickGroup,
  statusOf,
  validateBatch,
  type Answer,
  type BatchErrorCode,
  type Prediction,
  type RuleStatus,
} from "./rules";

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

export const DEFAULT_WORKERS = 8;
/** pg_advisory_xact_lock key for G6: every batch admission runs one at a time. */
export const ADMIT_LOCK_KEY = 6006;
/** paused = true -> COMMIT, wait 200 ms (DESIGN §6 G4). */
export const PAUSE_POLL_MS = 200;
/** Queue empty -> wait at most this long; admitBatch()/setPaused(false) wake workers sooner. */
export const IDLE_POLL_MS = 200;
/** Back-off after an unexpected DB/runtime error in a worker loop. */
export const ERROR_BACKOFF_MS = 1000;
/** Upstream name recorded when a reply has no X-Upstream header (DESIGN §6 G5). */
export const UNKNOWN_UPSTREAM = "unknown";

const LOG = "[dispatcher]";

// ---------------------------------------------------------------------------
// Shared process state (on globalThis so Next dev HMR does not start a 2nd set)
// ---------------------------------------------------------------------------

interface DispatcherRuntime {
  pool: Pool | null;
  running: boolean;
  stopping: boolean;
  workers: Promise<void>[];
  wakers: Set<() => void>;
}

const G = globalThis as typeof globalThis & {
  __coolercheckDispatcher?: DispatcherRuntime;
  __coolercheckDispatcherPool?: Pool;
};

function runtime(): DispatcherRuntime {
  G.__coolercheckDispatcher ??= { pool: null, running: false, stopping: false, workers: [], wakers: new Set() };
  return G.__coolercheckDispatcher;
}

/** Lazily created pool from DATABASE_URL (shared by the API path and the workers). */
export function getPool(): Pool {
  if (!G.__coolercheckDispatcherPool) {
    const pool = new pg.Pool({
      connectionString: process.env.DATABASE_URL,
      max: Number(process.env.PG_POOL_MAX ?? 20) || 20,
    });
    // An idle client losing its connection must not crash the web process.
    pool.on("error", (err) => console.error(LOG, "idle pg client error:", err.message));
    G.__coolercheckDispatcherPool = pool;
  }
  return G.__coolercheckDispatcherPool;
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/** Sleep up to `ms`, or until wakeDispatcher() is called. */
function idle(ms: number): Promise<void> {
  const rt = runtime();
  return new Promise((resolve) => {
    const done = () => {
      clearTimeout(timer);
      rt.wakers.delete(done);
      resolve();
    };
    const timer = setTimeout(done, ms);
    rt.wakers.add(done);
  });
}

/** Wake idle/paused workers now (new items or un-pause). Safe to call any time. */
export function wakeDispatcher(): void {
  for (const w of [...runtime().wakers]) w();
}

function errMsg(e: unknown): string {
  if (e instanceof Error) {
    const cause = (e as Error & { cause?: unknown }).cause;
    const c = cause instanceof Error ? `: ${cause.message}` : "";
    return `${e.message}${c}`;
  }
  return String(e);
}

/** COMMIT on success, ROLLBACK on throw; a client whose ROLLBACK failed is discarded. */
async function withTx<T>(pool: Pool, fn: (c: PoolClient) => Promise<T>): Promise<T> {
  const client = await pool.connect();
  let broken: Error | undefined;
  try {
    await client.query("BEGIN");
    const out = await fn(client);
    await client.query("COMMIT");
    return out;
  } catch (e) {
    try {
      await client.query("ROLLBACK");
    } catch (rbErr) {
      broken = rbErr instanceof Error ? rbErr : new Error(String(rbErr));
    }
    throw e;
  } finally {
    client.release(broken);
  }
}

// ---------------------------------------------------------------------------
// G6 · admitBatch (API side)
// ---------------------------------------------------------------------------

export interface AdmitFile {
  /** Original filename from the upload; any directory part is dropped. */
  name: string;
  /** Whole file content. */
  bytes: Uint8Array;
  /** Size in bytes; defaults to bytes.length. */
  size?: number;
}

export interface AdmitInput {
  userId: number;
  unit: string;
  urgent: boolean;
  files: readonly AdmitFile[];
}

export type AdmitResult =
  | {
      ok: true;
      httpStatus: 201;
      batchId: number;
      itemIds: number[];
      n: number;
      /** P after this batch (normal QUEUED + PROCESSING). */
      pending: number;
    }
  | {
      ok: false;
      httpStatus: 400;
      code: BatchErrorCode;
      message: string;
      file?: string;
    }
  | {
      ok: false;
      httpStatus: 429;
      code: "G6_CAPACITY";
      message: string;
      /** Seconds, same value as headers["Retry-After"]. */
      retryAfter: number;
      headers: { "Retry-After": string };
      n: number;
      /** P at the time of the check. */
      pending: number;
    };

/** G6's P: normal items in QUEUED or PROCESSING, system-wide (also `telemetry-pending`). */
export async function countPending(db: Pool | PoolClient = getPool()): Promise<number> {
  const r = await db.query<{ p: number }>(
    "SELECT count(*)::int AS p FROM items WHERE urgent = false AND state IN ('QUEUED','PROCESSING')",
  );
  return r.rows[0].p;
}

function baseName(name: string): string {
  const parts = String(name).split(/[\\/]/);
  return parts[parts.length - 1];
}

function toBuffer(b: Uint8Array): Buffer {
  return Buffer.isBuffer(b) ? b : Buffer.from(b.buffer, b.byteOffset, b.byteLength);
}

/**
 * Accept or reject one batch. G1–G3 first (no DB), then G6 inside one transaction that
 * holds pg_advisory_xact_lock(6006): count P, checkCapacity(P, n, urgent), and only then
 * INSERT. Any rejection writes no row.
 *   P + n = 200 -> 201 · 201 -> 429 Retry-After 60 · 209 -> 429 Retry-After 120.
 */
export async function admitBatch(input: AdmitInput, opts: { pool?: Pool } = {}): Promise<AdmitResult> {
  const pool = opts.pool ?? getPool();
  const urgent = input.urgent === true;
  const files = input.files.map((f) => ({ name: baseName(f.name), bytes: f.bytes, size: f.size ?? f.bytes.length }));

  const check = validateBatch(files, urgent);
  if (!check.ok) {
    return {
      ok: false,
      httpStatus: 400,
      code: check.code,
      message: check.message,
      ...(check.file !== undefined ? { file: check.file } : {}),
    };
  }
  const n = files.length;

  const client = await pool.connect();
  let broken: Error | undefined;
  let result: AdmitResult;
  try {
    await client.query("BEGIN");
    await client.query("SELECT pg_advisory_xact_lock($1)", [ADMIT_LOCK_KEY]);
    const P = await countPending(client);
    const cap = checkCapacity(P, n, urgent);
    if (!cap.ok) {
      await client.query("ROLLBACK");
      return {
        ok: false,
        httpStatus: 429,
        code: "G6_CAPACITY",
        message: cap.message,
        retryAfter: cap.retryAfter,
        headers: { "Retry-After": String(cap.retryAfter) },
        n,
        pending: P,
      };
    }

    const b = await client.query<{ id: number }>(
      "INSERT INTO batches (user_id, unit, urgent) VALUES ($1, $2, $3) RETURNING id",
      [input.userId, input.unit, urgent],
    );
    const batchId = Number(b.rows[0].id);

    // One multi-row INSERT in item_no order, so ids (the G4 tie-break) follow the upload order.
    const params: unknown[] = [];
    const rows: string[] = [];
    files.forEach((f, i) => {
      const k = params.length;
      params.push(batchId, i + 1, f.name, toBuffer(f.bytes), input.unit, urgent);
      rows.push(`($${k + 1}, $${k + 2}, $${k + 3}, $${k + 4}, $${k + 5}, $${k + 6})`);
    });
    const ins = await client.query<{ id: string }>(
      `INSERT INTO items (batch_id, item_no, filename, image, unit, urgent) VALUES ${rows.join(", ")}
       RETURNING id`,
      params,
    );
    await client.query("COMMIT");
    result = {
      ok: true,
      httpStatus: 201,
      batchId,
      itemIds: ins.rows.map((r) => Number(r.id)),
      n,
      pending: urgent ? P : P + n,
    };
  } catch (e) {
    try {
      await client.query("ROLLBACK");
    } catch (rbErr) {
      broken = rbErr instanceof Error ? rbErr : new Error(String(rbErr));
    }
    throw e;
  } finally {
    client.release(broken);
  }

  wakeDispatcher();
  return result;
}

/** HTTP Response for an AdmitResult (JSON body, Retry-After on 429). */
export function admitResultToResponse(r: AdmitResult): Response {
  const headers: Record<string, string> = { "Content-Type": "application/json; charset=utf-8" };
  let body: Record<string, unknown>;
  if (r.ok) {
    body = { batchId: r.batchId, itemIds: r.itemIds, n: r.n };
  } else if (r.httpStatus === 429) {
    headers["Retry-After"] = r.headers["Retry-After"];
    body = { error: r.message, code: r.code, retryAfter: r.retryAfter };
  } else {
    body = { error: r.message, code: r.code, ...(r.file !== undefined ? { file: r.file } : {}) };
  }
  return new Response(JSON.stringify(body), { status: r.httpStatus, headers });
}

// ---------------------------------------------------------------------------
// G4 · claim the next item (one worker at a time via the dispatcher_state row lock)
// ---------------------------------------------------------------------------

export interface ClaimedItem {
  id: number;
  seq: number;
  urgent: boolean;
  /** Attempts already made (0 for a fresh item; >0 only for a re-queued one). */
  attempts: number;
}

export type ClaimResult =
  | { kind: "item"; item: ClaimedItem }
  | { kind: "paused" }
  | { kind: "empty" };

/**
 * DESIGN §6 G4. The dispatcher_state row lock serialises all workers, so seq follows the
 * real pick order; FOR UPDATE SKIP LOCKED on items keeps a claim from ever blocking on,
 * or double-taking, a row another transaction holds.
 */
export async function claimNextItem(pool: Pool = getPool()): Promise<ClaimResult> {
  return withTx(pool, async (c) => {
    let st = await c.query<{ paused: boolean; next_seq: number; urgent_streak: number }>(
      "SELECT paused, next_seq, urgent_streak FROM dispatcher_state WHERE id = 1 FOR UPDATE",
    );
    if (st.rowCount === 0) {
      await c.query(
        "INSERT INTO dispatcher_state (id, paused, next_seq, urgent_streak) VALUES (1, false, 1, 0) ON CONFLICT (id) DO NOTHING",
      );
      st = await c.query("SELECT paused, next_seq, urgent_streak FROM dispatcher_state WHERE id = 1 FOR UPDATE");
    }
    const state = st.rows[0];
    if (state.paused) return { kind: "paused" } as const;

    const ex = await c.query<{ has_urgent: boolean; has_normal: boolean }>(
      `SELECT EXISTS (SELECT 1 FROM items WHERE state = 'QUEUED' AND urgent = true)  AS has_urgent,
              EXISTS (SELECT 1 FROM items WHERE state = 'QUEUED' AND urgent = false) AS has_normal`,
    );
    const pick = pickGroup(ex.rows[0].has_urgent, ex.rows[0].has_normal, state.urgent_streak);
    if (pick.group === null) return { kind: "empty" } as const;

    const it = await c.query<{ id: string; seq: number | null; attempts: number }>(
      `SELECT id, seq, attempts FROM items
        WHERE state = 'QUEUED' AND urgent = $1
        ORDER BY created_at, id
        LIMIT 1
        FOR UPDATE SKIP LOCKED`,
      [pick.group === "urgent"],
    );
    if (it.rowCount === 0) return { kind: "empty" } as const; // only if another tx holds it; retry soon

    const row = it.rows[0];
    const firstPick = row.seq === null; // seq is given on the first pick only
    const seq = firstPick ? state.next_seq : row.seq!;
    await c.query("UPDATE items SET state = 'PROCESSING', seq = $2 WHERE id = $1", [row.id, seq]);
    await c.query(
      "UPDATE dispatcher_state SET next_seq = next_seq + $1, urgent_streak = $2 WHERE id = 1",
      [firstPick ? 1 : 0, pick.urgentStreak],
    );
    return {
      kind: "item",
      item: { id: Number(row.id), seq, urgent: pick.group === "urgent", attempts: row.attempts },
    } as const;
  });
}

// ---------------------------------------------------------------------------
// Call NGINX (DESIGN §5)
// ---------------------------------------------------------------------------

export type AiOutcome =
  | { ok: true; body: unknown; prediction: Prediction; upstream: string | null; requestId: string | null }
  | { ok: false; error: string; httpStatus: number | null; upstream: string | null; requestId: string | null };

function mimeOf(filename: string): string {
  return /\.png$/i.test(filename) ? "image/png" : "image/jpeg";
}

function headerOrNull(h: Headers, name: string): string | null {
  const v = h.get(name);
  return v === null || v.trim() === "" ? null : v;
}

/**
 * One attempt: POST /v1/predict with Bearer AI_API_KEY and a 60 s AbortController
 * (ATTEMPT_TIMEOUT_MS covers headers and body). Success = HTTP 200 + JSON of the right
 * shape; anything else (401, 5xx, 502/504, connect error, timeout, bad JSON) is a failure.
 */
export async function callAi(filename: string, image: Uint8Array): Promise<AiOutcome> {
  const base = process.env.AI_BASE_URL || "http://nginx:8080";
  const url = new URL("/v1/predict", base);
  url.searchParams.set("model", process.env.AI_MODEL || "trained");

  const form = new FormData();
  form.append("file", new Blob([new Uint8Array(image)], { type: mimeOf(filename) }), filename);

  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), ATTEMPT_TIMEOUT_MS);
  let upstream: string | null = null;
  let requestId: string | null = null;
  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { Authorization: `Bearer ${process.env.AI_API_KEY ?? ""}` },
      body: form,
      signal: ctrl.signal,
    });
    upstream = headerOrNull(res.headers, "x-upstream");
    requestId = headerOrNull(res.headers, "x-request-id");
    const text = await res.text();
    if (res.status !== 200) {
      return { ok: false, error: `HTTP ${res.status}`, httpStatus: res.status, upstream, requestId };
    }
    let body: unknown;
    try {
      body = JSON.parse(text);
    } catch {
      return { ok: false, error: "response is not JSON", httpStatus: 200, upstream, requestId };
    }
    const prediction = parsePrediction(body);
    if (!prediction) {
      return { ok: false, error: "response JSON has the wrong shape", httpStatus: 200, upstream, requestId };
    }
    return { ok: true, body, prediction, upstream, requestId };
  } catch (e) {
    const error = ctrl.signal.aborted ? `timeout after ${ATTEMPT_TIMEOUT_MS} ms` : `request failed: ${errMsg(e)}`;
    return { ok: false, error, httpStatus: null, upstream, requestId };
  } finally {
    clearTimeout(timer);
  }
}

// ---------------------------------------------------------------------------
// upstream_stats (for /telemetry upstream-row)
// ---------------------------------------------------------------------------

/**
 * X-Upstream may list several peers when NGINX retried ("a:1, b:2", or " : " after an
 * internal redirect). Every peer before the last one failed; the last one gave `result`.
 * Only real peers (`host:port`) count. When no peer is up NGINX reports the upstream group's
 * name (e.g. `mock_ai`) instead; that is not a server, so it would show as a stray third
 * `upstream-row` that never recovers. Such values, and a missing header, record nothing.
 */
export function upstreamEntries(header: string | null, result: "ok" | "fail"): { upstream: string; result: "ok" | "fail" }[] {
  const names = (header ?? "")
    .split(/\s*,\s*|\s+:\s+/)
    .map((s) => s.trim())
    .filter((s) => /^[^\s:]+:\d+$/.test(s));
  if (names.length === 0) return [];
  return names.map((upstream, i) => ({ upstream, result: i === names.length - 1 ? result : "fail" }));
}

async function recordUpstream(pool: Pool, header: string | null, result: "ok" | "fail"): Promise<void> {
  for (const e of upstreamEntries(header, result)) {
    await pool.query(
      `INSERT INTO upstream_stats (upstream, count, last_result, last_ok_at, last_fail_at)
       VALUES ($1, 1, $2::text,
               CASE WHEN $2::text = 'ok'   THEN now() END,
               CASE WHEN $2::text = 'fail' THEN now() END)
       ON CONFLICT (upstream) DO UPDATE SET
         count        = upstream_stats.count + 1,
         last_result  = EXCLUDED.last_result,
         last_ok_at   = COALESCE(EXCLUDED.last_ok_at, upstream_stats.last_ok_at),
         last_fail_at = COALESCE(EXCLUDED.last_fail_at, upstream_stats.last_fail_at)`,
      [e.upstream, e.result],
    );
  }
}

// ---------------------------------------------------------------------------
// G5 · process one claimed item (at most 3 attempts in total)
// ---------------------------------------------------------------------------

async function finishOk(
  pool: Pool,
  id: number,
  out: Extract<AiOutcome, { ok: true }>,
  answer: Answer,
  status: RuleStatus,
): Promise<boolean> {
  const r = await pool.query(
    `UPDATE items SET state = 'DONE', status = $2, original_status = COALESCE(original_status, $2),
            raw = $3::jsonb, cola = $4, fanta = $5, sprite = $6,
            upstream = $7, request_id = $8, last_error = NULL, finished_at = now()
      WHERE id = $1 AND state = 'PROCESSING'`,
    [id, status, JSON.stringify(out.body), answer.cola, answer.fanta, answer.sprite, out.upstream, out.requestId],
  );
  return (r.rowCount ?? 0) > 0;
}

async function finishError(
  pool: Pool,
  id: number,
  error: string,
  upstream: string | null,
  requestId: string | null,
): Promise<boolean> {
  const r = await pool.query(
    `UPDATE items SET state = 'DONE', status = 'ERROR', original_status = COALESCE(original_status, 'ERROR'),
            upstream = COALESCE($3, upstream), request_id = COALESCE($4, request_id),
            last_error = $2, finished_at = now()
      WHERE id = $1 AND state = 'PROCESSING'`,
    [id, error, upstream, requestId],
  );
  return (r.rowCount ?? 0) > 0;
}

async function noteFailure(
  pool: Pool,
  id: number,
  error: string,
  upstream: string | null,
  requestId: string | null,
): Promise<boolean> {
  const r = await pool.query(
    `UPDATE items SET last_error = $2, upstream = COALESCE($3, upstream), request_id = COALESCE($4, request_id)
      WHERE id = $1 AND state = 'PROCESSING'`,
    [id, error, upstream, requestId],
  );
  return (r.rowCount ?? 0) > 0;
}

/**
 * DESIGN §6 G5. The item stays PROCESSING through every attempt (still counted in P).
 * Each attempt: attempts += 1 committed first -> callAi (60 s) -> success: store raw,
 * counts, R1–R4 + G7 status, DONE · failure with attempts < 3: wait 500 ms, retry ·
 * failure with attempts = 3: ERROR, DONE. There is never a 4th attempt.
 * If the row disappears (test reset), the worker just stops.
 */
export async function processItem(item: ClaimedItem, pool: Pool = getPool()): Promise<void> {
  const img = await pool.query<{ filename: string; image: Buffer }>(
    "SELECT filename, image FROM items WHERE id = $1 AND state = 'PROCESSING'",
    [item.id],
  );
  if (img.rowCount === 0) return;
  const { filename, image } = img.rows[0];

  let attempts = item.attempts;
  for (;;) {
    if (attempts >= MAX_ATTEMPTS) {
      // Only for an item re-queued after a crash mid-attempt: its budget is already used.
      await finishError(pool, item.id, "no attempts left after dispatcher restart", null, null);
      return;
    }
    const inc = await pool.query<{ attempts: number }>(
      "UPDATE items SET attempts = attempts + 1 WHERE id = $1 AND state = 'PROCESSING' RETURNING attempts",
      [item.id],
    );
    if (inc.rowCount === 0) return;
    attempts = inc.rows[0].attempts;

    const out = await callAi(filename, image);

    if (out.ok) {
      const answer = countAnswer(out.prediction);
      const status = statusOf(answer);
      if (await finishOk(pool, item.id, out, answer, status)) await recordUpstream(pool, out.upstream, "ok");
      return;
    }

    const msg = `attempt ${attempts}/${MAX_ATTEMPTS}: ${out.error}`;
    if (afterFailure(attempts) === "error") {
      if (await finishError(pool, item.id, msg, out.upstream, out.requestId)) {
        await recordUpstream(pool, out.upstream, "fail");
      }
      return;
    }
    if (!(await noteFailure(pool, item.id, msg, out.upstream, out.requestId))) return;
    await recordUpstream(pool, out.upstream, "fail");
    await sleep(RETRY_DELAY_MS);
  }
}

// ---------------------------------------------------------------------------
// Worker loops
// ---------------------------------------------------------------------------

async function workerLoop(no: number, pool: Pool): Promise<void> {
  const rt = runtime();
  while (!rt.stopping) {
    let claimed: ClaimedItem | null = null;
    try {
      const r = await claimNextItem(pool);
      if (r.kind === "item") {
        claimed = r.item;
        await processItem(r.item, pool);
        continue;
      }
      await idle(r.kind === "paused" ? PAUSE_POLL_MS : IDLE_POLL_MS);
    } catch (e) {
      console.error(LOG, `worker ${no}:`, errMsg(e));
      if (claimed) {
        // Not an AI failure: hand the item back (seq and attempts are kept) instead of
        // leaving it PROCESSING forever or marking it ERROR.
        await pool
          .query("UPDATE items SET state = 'QUEUED' WHERE id = $1 AND state = 'PROCESSING'", [claimed.id])
          .catch((e2) => console.error(LOG, `worker ${no}: requeue ${claimed!.id} failed:`, errMsg(e2)));
      }
      await idle(ERROR_BACKOFF_MS);
    }
  }
}

/**
 * Startup housekeeping, retried until the DB answers: make sure dispatcher_state row 1
 * exists and, when `recoverOrphans`, put items left PROCESSING by a previous process back
 * to QUEUED (seq and attempts are kept, so G4 order and the G5 budget still hold).
 */
async function prepare(pool: Pool, recoverOrphans: boolean): Promise<void> {
  const rt = runtime();
  while (!rt.stopping) {
    try {
      await pool.query(
        "INSERT INTO dispatcher_state (id, paused, next_seq, urgent_streak) VALUES (1, false, 1, 0) ON CONFLICT (id) DO NOTHING",
      );
      if (recoverOrphans) {
        const r = await pool.query("UPDATE items SET state = 'QUEUED' WHERE state = 'PROCESSING'");
        if (r.rowCount) console.warn(LOG, `re-queued ${r.rowCount} item(s) left PROCESSING by a previous run`);
      }
      return;
    } catch (e) {
      console.error(LOG, "waiting for database:", errMsg(e));
      await idle(ERROR_BACKOFF_MS);
    }
  }
}

export interface StartOptions {
  /** Number of workers; default DISPATCHER_WORKERS or 8. 0 = do not start. */
  workers?: number;
  pool?: Pool;
  /** Re-queue PROCESSING items at startup (default true; only one web process runs workers). */
  recoverOrphans?: boolean;
}

/** Start the worker loops once per process. Further calls are no-ops. Returns the worker count. */
export function startDispatcher(opts: StartOptions = {}): number {
  const rt = runtime();
  if (rt.running) return rt.workers.length;

  const envWorkers = Number.parseInt(process.env.DISPATCHER_WORKERS ?? "", 10);
  const count = opts.workers ?? (Number.isFinite(envWorkers) && envWorkers >= 0 ? envWorkers : DEFAULT_WORKERS);
  if (count <= 0) return 0;

  const pool = opts.pool ?? getPool();
  rt.pool = pool;
  rt.running = true;
  rt.stopping = false;
  const ready = prepare(pool, opts.recoverOrphans ?? true);
  rt.workers = Array.from({ length: count }, (_, i) =>
    ready.then(() => workerLoop(i + 1, pool)).catch((e) => console.error(LOG, `worker ${i + 1} exited:`, errMsg(e))),
  );
  console.log(LOG, `started ${count} worker(s)`);
  return count;
}

/** Stop all workers after their current item finishes (tests / graceful shutdown). */
export async function stopDispatcher(): Promise<void> {
  const rt = runtime();
  if (!rt.running) return;
  rt.stopping = true;
  wakeDispatcher();
  await Promise.all(rt.workers);
  rt.workers = [];
  rt.running = false;
  rt.stopping = false;
  rt.pool = null;
}

export function isDispatcherRunning(): boolean {
  return runtime().running;
}

// ---------------------------------------------------------------------------
// Test API helpers (DESIGN §7.3)
// ---------------------------------------------------------------------------

/** POST /api/test/dispatcher {"paused": bool}. */
export async function setPaused(paused: boolean, pool: Pool = getPool()): Promise<void> {
  await pool.query(
    `INSERT INTO dispatcher_state (id, paused, next_seq, urgent_streak) VALUES (1, $1, 1, 0)
     ON CONFLICT (id) DO UPDATE SET paused = EXCLUDED.paused`,
    [paused],
  );
  if (!paused) wakeDispatcher();
}

export async function getDispatcherState(
  pool: Pool = getPool(),
): Promise<{ paused: boolean; nextSeq: number; urgentStreak: number }> {
  const r = await pool.query<{ paused: boolean; next_seq: number; urgent_streak: number }>(
    "SELECT paused, next_seq, urgent_streak FROM dispatcher_state WHERE id = 1",
  );
  const s = r.rows[0] ?? { paused: false, next_seq: 1, urgent_streak: 0 };
  return { paused: s.paused, nextSeq: s.next_seq, urgentStreak: s.urgent_streak };
}

/**
 * POST /api/test/reset: delete items · batches · overrides · upstream_stats · mock_attempts,
 * keep users, and set paused = false · next_seq = 1 · urgent_streak = 0, in one transaction.
 * The dispatcher_state row is locked first, so no claim interleaves with the reset; an item
 * a worker is still calling NGINX for simply vanishes and that worker moves on.
 */
export async function resetQueue(pool: Pool = getPool()): Promise<void> {
  await withTx(pool, async (c) => {
    await c.query(
      "INSERT INTO dispatcher_state (id, paused, next_seq, urgent_streak) VALUES (1, false, 1, 0) ON CONFLICT (id) DO NOTHING",
    );
    await c.query("SELECT 1 FROM dispatcher_state WHERE id = 1 FOR UPDATE");
    await c.query("SELECT pg_advisory_xact_lock($1)", [ADMIT_LOCK_KEY]);
    await c.query("DELETE FROM overrides");
    await c.query("DELETE FROM items");
    await c.query("DELETE FROM batches");
    await c.query("DELETE FROM upstream_stats");
    await c.query("DELETE FROM mock_attempts");
    await c.query("UPDATE dispatcher_state SET paused = false, next_seq = 1, urgent_streak = 0 WHERE id = 1");
  });
  wakeDispatcher();
}
