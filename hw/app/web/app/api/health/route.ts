/**
 * GET /api/health → 200 {"status":"ok"} (DESIGN 7.1 · FR-18).
 * Public. Answers 503 {"status":"starting"} until the database answers, so
 * `ok` means the web can really serve logins.
 */
import { pool } from "@/lib/pg";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(): Promise<Response> {
  try {
    await pool().query("SELECT 1 FROM users LIMIT 1");
    return Response.json({ status: "ok" }, { headers: { "Cache-Control": "no-store" } });
  } catch (e) {
    console.error("[api/health] db not ready:", (e as Error).message);
    return Response.json({ status: "starting" }, { status: 503, headers: { "Cache-Control": "no-store" } });
  }
}
