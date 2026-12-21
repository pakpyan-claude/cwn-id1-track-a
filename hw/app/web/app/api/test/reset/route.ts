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
  // Workers lock dispatcher_state first, then items; take the locks in the same order
  // (row first, then the tables) so a reset during dispatch cannot deadlock. Retry once more on 40P01.
  for (let attempt = 1; ; attempt++) {
    const c = await pool().connect();
    try {
      await c.query("BEGIN");
      await c.query(
        "INSERT INTO dispatcher_state (id, paused, next_seq, urgent_streak) VALUES (1, false, 1, 0) ON CONFLICT (id) DO NOTHING",
      );
      await c.query("SELECT 1 FROM dispatcher_state WHERE id = 1 FOR UPDATE");
      await c.query("LOCK TABLE overrides, items, batches, upstream_stats, mock_attempts IN ACCESS EXCLUSIVE MODE");
      await c.query("TRUNCATE overrides, items, batches, upstream_stats, mock_attempts");
      await c.query("UPDATE dispatcher_state SET paused = false, next_seq = 1, urgent_streak = 0 WHERE id = 1");
      await c.query("COMMIT");
      break;
    } catch (e) {
      await c.query("ROLLBACK").catch(() => undefined);
      const code = (e as { code?: string }).code;
      if (code === "40P01" && attempt < 5) {
        await new Promise((r) => setTimeout(r, 100 * attempt));
        continue;
      }
      console.error("[api/test/reset] failed:", e);
      return json({ error: "reset ไม่สำเร็จ", code: "DB_ERROR" }, 500);
    } finally {
      c.release();
    }
  }
  return json({ ok: true, paused: false, next_seq: 1, urgent_streak: 0 });
}
