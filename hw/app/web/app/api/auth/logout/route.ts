/** POST /api/auth/logout → clears the session cookie. GET does the same and redirects to /login. */
import { json } from "@/lib/api";
import { sessionClearCookie } from "@/lib/session";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function POST(): Promise<Response> {
  return json({ ok: true }, 200, { "Set-Cookie": sessionClearCookie() });
}

export async function GET(req: Request): Promise<Response> {
  return new Response(null, {
    status: 303,
    headers: { Location: new URL("/login", req.url).toString(), "Set-Cookie": sessionClearCookie() },
  });
}
