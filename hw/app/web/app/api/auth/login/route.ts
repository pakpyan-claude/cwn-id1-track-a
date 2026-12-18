/**
 * POST /api/auth/login (FR-01)
 *   body JSON {"username","password"} or form-urlencoded/multipart with the same fields.
 *   200 {"ok":true,"user":{username,role,unit},"redirect":"/submit|/results|/telemetry"} + Set-Cookie cc_session
 *   401 {"error":"ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง","code":"BAD_LOGIN"} and no cookie.
 * A plain HTML form post (no JSON Accept) gets 303 to the home page, or to /login?error=1.
 * Passwords are checked in SQL with pgcrypto crypt() against the bcrypt hash seeded by schema.sql.
 */
import { pool } from "@/lib/pg";
import { apiError, json } from "@/lib/api";
import { homeFor, sessionSetCookie, signSession, type SessionUser } from "@/lib/session";
import type { Role } from "@/lib/rules";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const BAD_LOGIN = "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง";

export async function POST(req: Request): Promise<Response> {
  const ctype = req.headers.get("content-type") ?? "";
  const isForm = !ctype.includes("application/json");
  const wantsHtml = isForm && !(req.headers.get("accept") ?? "").includes("application/json");

  let username = "";
  let password = "";
  try {
    if (isForm) {
      const f = await req.formData();
      username = String(f.get("username") ?? "");
      password = String(f.get("password") ?? "");
    } else {
      const b = (await req.json()) as { username?: unknown; password?: unknown };
      username = typeof b.username === "string" ? b.username : "";
      password = typeof b.password === "string" ? b.password : "";
    }
  } catch {
    return apiError(400, "BAD_BODY", "รูปแบบคำขอไม่ถูกต้อง");
  }
  username = username.trim();

  let user: SessionUser | null = null;
  if (username && password) {
    const r = await pool().query<{ id: number; username: string; role: Role; unit: string | null }>(
      `SELECT id, username, role, unit FROM users
        WHERE username = $1 AND password_hash = crypt($2, password_hash)`,
      [username, password],
    );
    if (r.rows[0]) user = r.rows[0];
  }

  if (!user) {
    if (wantsHtml) return redirect(req, "/login?error=1");
    return apiError(401, "BAD_LOGIN", BAD_LOGIN);
  }

  const cookie = sessionSetCookie(await signSession(user));
  const home = homeFor(user.role);
  if (wantsHtml) return redirect(req, home, cookie);
  return json(
    { ok: true, user: { username: user.username, role: user.role, unit: user.unit }, redirect: home },
    200,
    { "Set-Cookie": cookie },
  );
}

function redirect(req: Request, path: string, cookie?: string): Response {
  const headers: Record<string, string> = { Location: new URL(path, req.url).toString() };
  if (cookie) headers["Set-Cookie"] = cookie;
  return new Response(null, { status: 303, headers });
}
