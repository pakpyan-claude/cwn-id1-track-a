/**
 * POST /api/test/dispatcher body {"paused": true|false} (DESIGN 7.3 · FR-16)
 * Needs ENABLE_TEST_API=1 and X-Test-Key. Sets dispatcher_state.paused; the
 * Dispatcher reads it in its pick transaction (DESIGN §6 G4).
 * GET returns the current dispatcher_state (same key check).
 */
import { pool } from "@/lib/pg";
import { apiError, checkTestKey, json } from "@/lib/api";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function POST(req: Request): Promise<Response> {
  const denied = checkTestKey(req);
  if (denied) return denied;
  let paused: unknown;
  try {
    paused = ((await req.json()) as { paused?: unknown }).paused;
  } catch {
    return apiError(400, "BAD_BODY", 'body ต้องเป็น {"paused": true} หรือ {"paused": false}');
  }
  if (typeof paused !== "boolean") {
    return apiError(400, "BAD_BODY", 'body ต้องเป็น {"paused": true} หรือ {"paused": false}');
  }
  const r = await pool().query<{ paused: boolean; next_seq: number; urgent_streak: number }>(
    `INSERT INTO dispatcher_state (id, paused) VALUES (1, $1)
     ON CONFLICT (id) DO UPDATE SET paused = EXCLUDED.paused
     RETURNING paused, next_seq, urgent_streak`,
    [paused],
  );
  return json({ ok: true, ...r.rows[0] });
}

export async function GET(req: Request): Promise<Response> {
  const denied = checkTestKey(req);
  if (denied) return denied;
  const r = await pool().query("SELECT paused, next_seq, urgent_streak FROM dispatcher_state WHERE id = 1");
  return json(r.rows[0] ?? null);
}
