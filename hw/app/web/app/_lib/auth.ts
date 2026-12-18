/**
 * Page-side G12 (B07): pages read the `cc_session` cookie on the server and
 * send anyone without the right role back to /login (DESIGN 7.4). APIs answer 403 themselves.
 */
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { SESSION_COOKIE, verifySession, type SessionUser } from "@/lib/session";
import { pageAllowed } from "@/lib/rules";

export async function currentUser(): Promise<SessionUser | null> {
  const jar = await cookies();
  return verifySession(jar.get(SESSION_COOKIE)?.value ?? null);
}

/** Session user allowed to open `path`, or redirect("/login"). */
export async function requirePage(path: string): Promise<SessionUser> {
  const user = await currentUser();
  if (!user || pageAllowed(user.role, path) !== true) redirect("/login");
  return user;
}
