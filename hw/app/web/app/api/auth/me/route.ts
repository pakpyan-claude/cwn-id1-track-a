/** GET /api/auth/me → {"user": {username, role, unit} | null}. Public; pages use it to show who is logged in. */
import { json } from "@/lib/api";
import { getSessionFromRequest } from "@/lib/session";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(req: Request): Promise<Response> {
  const u = await getSessionFromRequest(req);
  return json({ user: u ? { username: u.username, role: u.role, unit: u.unit } : null });
}
