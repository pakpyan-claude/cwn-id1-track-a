/**
 * POST /api/test/reset (DESIGN 7.3 · FR-16) — needs ENABLE_TEST_API=1 and X-Test-Key.
 * Deletes items · batches · overrides · upstream_stats · mock_attempts, keeps users,
 * and sets dispatcher_state paused=false · next_seq=1 · urgent_streak=0.
 * Identities are NOT restarted: an in-flight worker that finishes after the reset
 * must not write into a new item that reused an old id.
 */
import { pool } from "@/lib/pg";
import { checkTestKey, json } from "@/lib/api";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function POST(req: Request): Promise<Response> {
  const denied = checkTestKey(req);
  if (denied) return denied;
  const c = await pool().connect();
  try {
    await c.query("BEGIN");
    await c.query("TRUNCATE overrides, items, batches, upstream_stats, mock_attempts");
    await c.query(
      `INSERT INTO dispatcher_state (id, paused, next_seq, urgent_streak) VALUES (1, false, 1, 0)
       ON CONFLICT (id) DO UPDATE SET paused = false, next_seq = 1, urgent_streak = 0`,
    );
    await c.query("COMMIT");
  } catch (e) {
    await c.query("ROLLBACK").catch(() => undefined);
    console.error("[api/test/reset] failed:", e);
    return json({ error: "reset ไม่สำเร็จ", code: "DB_ERROR" }, 500);
  } finally {
    c.release();
  }
  return json({ ok: true, paused: false, next_seq: 1, urgent_streak: 0 });
}
