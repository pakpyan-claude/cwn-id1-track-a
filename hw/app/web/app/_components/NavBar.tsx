import Link from "next/link";
import { can } from "@/lib/rules";
import type { SessionUser } from "@/lib/session";
import LogoutButton from "./LogoutButton";

const LINKS = [
  { href: "/submit", label: "ส่งงาน", action: "submit" },
  { href: "/results", label: "ผล", action: "viewResults" },
  { href: "/report", label: "รายงานรายวัน", action: "viewReport" },
  { href: "/telemetry", label: "สถานะระบบ", action: "viewTelemetry" },
] as const;

export default function NavBar({ user }: { user: SessionUser | null }) {
  return (
    <header className="nav">
      <a href={user ? "/" : "/login"} className="brand">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/logo.png" alt="" width={32} height={32} />
        <span>CoolerCheck</span>
      </a>
      {user && (
        <nav>
          {LINKS.filter((l) => can(user.role, l.action)).map((l) => (
            <Link key={l.href} href={l.href}>
              {l.label}
            </Link>
          ))}
        </nav>
      )}
      <div className="who">
        {user ? (
          <>
            <span data-testid="current-user" data-role={user.role} data-unit={user.unit ?? ""}>
              {user.username} · {user.role}
              {user.unit ? ` · ${user.unit}` : ""}
            </span>
            <LogoutButton />
          </>
        ) : (
          <a href="/login">เข้าสู่ระบบ</a>
        )}
      </div>
    </header>
  );
}
