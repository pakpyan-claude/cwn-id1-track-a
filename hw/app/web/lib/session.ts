/**
 * Stateless signed-cookie session (B06 · auth).
 *
 * Cookie `cc_session` = base64url(JSON payload) + "." + base64url(HMAC-SHA256).
 * Uses Web Crypto only (no `node:crypto`, no Next imports), so the same code runs
 * in route handlers, server components, and middleware/proxy (Edge or Node).
 *
 * Secret: SESSION_SECRET, else DATABASE_URL (contains the DB password and is set
 * by docker-compose for `web`), else a fixed dev string. Every runtime of the same
 * container derives the same secret, so tokens verify everywhere.
 */
import type { Role } from "./rules";

export const SESSION_COOKIE = "cc_session";
export const SESSION_TTL_SECONDS = 12 * 60 * 60;

export interface SessionUser {
  id: number;
  username: string;
  role: Role;
  unit: string | null;
}

interface Payload extends SessionUser {
  exp: number; // unix seconds
}

const enc = new TextEncoder();
const dec = new TextDecoder();

function secret(): string {
  return process.env.SESSION_SECRET || process.env.DATABASE_URL || "coolercheck-dev-session-secret";
}

let keyCache: { secret: string; key: Promise<CryptoKey> } | null = null;

function hmacKey(): Promise<CryptoKey> {
  const s = secret();
  if (!keyCache || keyCache.secret !== s) {
    keyCache = {
      secret: s,
      key: crypto.subtle.importKey("raw", enc.encode(s), { name: "HMAC", hash: "SHA-256" }, false, [
        "sign",
        "verify",
      ]),
    };
  }
  return keyCache.key;
}

function b64urlEncode(bytes: Uint8Array): string {
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function b64urlDecode(s: string): Uint8Array<ArrayBuffer> | null {
  if (!/^[A-Za-z0-9_-]*$/.test(s)) return null;
  const pad = s.length % 4 === 0 ? "" : "=".repeat(4 - (s.length % 4));
  try {
    const bin = atob(s.replace(/-/g, "+").replace(/_/g, "/") + pad);
    const out = new Uint8Array(new ArrayBuffer(bin.length));
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  } catch {
    return null;
  }
}

export async function signSession(user: SessionUser, now: number = Date.now()): Promise<string> {
  const payload: Payload = {
    id: user.id,
    username: user.username,
    role: user.role,
    unit: user.unit,
    exp: Math.floor(now / 1000) + SESSION_TTL_SECONDS,
  };
  const body = b64urlEncode(enc.encode(JSON.stringify(payload)));
  const sig = new Uint8Array(await crypto.subtle.sign("HMAC", await hmacKey(), enc.encode(body)));
  return `${body}.${b64urlEncode(sig)}`;
}

/** Returns the user when the token is well-formed, correctly signed and not expired; else null. */
export async function verifySession(token: string | null | undefined, now: number = Date.now()): Promise<SessionUser | null> {
  if (!token) return null;
  const dot = token.indexOf(".");
  if (dot <= 0 || dot !== token.lastIndexOf(".")) return null;
  const body = token.slice(0, dot);
  const sig = b64urlDecode(token.slice(dot + 1));
  if (!sig) return null;
  const ok = await crypto.subtle.verify("HMAC", await hmacKey(), sig, enc.encode(body));
  if (!ok) return null;
  const raw = b64urlDecode(body);
  if (!raw) return null;
  let p: Payload;
  try {
    p = JSON.parse(dec.decode(raw)) as Payload;
  } catch {
    return null;
  }
  if (typeof p.exp !== "number" || p.exp * 1000 <= now) return null;
  if (p.role !== "staff" && p.role !== "reviewer" && p.role !== "admin") return null;
  if (typeof p.id !== "number" || typeof p.username !== "string") return null;
  return { id: p.id, username: p.username, role: p.role, unit: p.unit ?? null };
}

/** Read one cookie value from a raw `Cookie` header. */
export function readCookie(cookieHeader: string | null | undefined, name: string): string | null {
  if (!cookieHeader) return null;
  for (const part of cookieHeader.split(";")) {
    const i = part.indexOf("=");
    if (i < 0) continue;
    if (part.slice(0, i).trim() === name) {
      const v = part.slice(i + 1).trim();
      try {
        return decodeURIComponent(v);
      } catch {
        return v;
      }
    }
  }
  return null;
}

/** Session of a Request (route handlers, middleware/proxy). */
export function getSessionFromRequest(req: Request): Promise<SessionUser | null> {
  return verifySession(readCookie(req.headers.get("cookie"), SESSION_COOKIE));
}

/** `Set-Cookie` value for a new session. Not `Secure`: the web is served over plain HTTP on :3430. */
export function sessionSetCookie(token: string): string {
  return `${SESSION_COOKIE}=${token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${SESSION_TTL_SECONDS}`;
}

export function sessionClearCookie(): string {
  return `${SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0`;
}

/** Landing page per role after login (G12). */
export function homeFor(role: Role): string {
  if (role === "staff") return "/submit";
  if (role === "reviewer") return "/results";
  return "/telemetry";
}
