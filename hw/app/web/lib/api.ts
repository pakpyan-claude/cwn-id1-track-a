/**
 * Shared helpers for the API routes (B06).
 *
 * Error body shape for every API: `{ "error": "<ข้อความภาษาไทย>", "code": "<CODE>" }`.
 * Pages show `error` as-is in `submit-error` / `override-error` / `login-error`.
 */
import { can, type Action } from "./rules";
import { getSessionFromRequest, type SessionUser } from "./session";

const NO_STORE = { "Cache-Control": "no-store" };

export function json(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", ...NO_STORE, ...headers },
  });
}

export function apiError(status: number, code: string, message: string, headers: Record<string, string> = {}): Response {
  return json({ error: message, code }, status, headers);
}

export function forbidden(message = "ไม่มีสิทธิ์ใช้งานส่วนนี้"): Response {
  return apiError(403, "FORBIDDEN", message);
}

/**
 * G12 for APIs: no session, or a role without `action` → 403 (DESIGN 7.4).
 * Returns the user, or the 403 Response to send back.
 */
export async function requireAction(req: Request, action: Action): Promise<SessionUser | Response> {
  const user = await getSessionFromRequest(req);
  if (!user || !can(user.role, action)) return forbidden();
  return user;
}

/** Test API gate (DESIGN 7.3): off unless ENABLE_TEST_API=1 (404) · wrong/missing X-Test-Key → 403. */
export function checkTestKey(req: Request): Response | null {
  if (process.env.ENABLE_TEST_API !== "1") return apiError(404, "TEST_API_DISABLED", "API ทดสอบปิดอยู่");
  const expected = process.env.TEST_KEY || "hw-test-key";
  const got = req.headers.get("x-test-key") ?? "";
  if (!safeEqual(got, expected)) return apiError(403, "BAD_TEST_KEY", "X-Test-Key ไม่ถูกต้อง");
  return null;
}

function safeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

/** Parse a positive integer path/query id; null when invalid. */
export function parseId(s: string | null | undefined): number | null {
  if (!s || !/^\d{1,15}$/.test(s)) return null;
  const n = Number(s);
  return n > 0 ? n : null;
}

export function isTruthyFlag(v: FormDataEntryValue | string | boolean | null | undefined): boolean {
  if (typeof v === "boolean") return v;
  if (typeof v !== "string") return false;
  return ["1", "true", "on", "yes"].includes(v.trim().toLowerCase());
}
