"use client";
import { useState, type FormEvent } from "react";

export default function LoginForm({ initialError }: { initialError: string | null }) {
  const [error, setError] = useState<string | null>(initialError);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ username: String(f.get("username") ?? ""), password: String(f.get("password") ?? "") }),
      });
      const body = await res.json().catch(() => ({}));
      if (res.ok && body.ok) {
        // Full load so the header and every server check see the new cookie.
        window.location.assign(body.redirect || "/");
        return;
      }
      setError(body.error || `เข้าสู่ระบบไม่สำเร็จ (HTTP ${res.status})`);
    } catch {
      setError("ติดต่อเซิร์ฟเวอร์ไม่ได้ โปรดลองใหม่");
    }
    setBusy(false);
  }

  return (
    <form method="post" action="/api/auth/login" onSubmit={onSubmit}>
      <div className="form-row">
        <label htmlFor="login-username">ชื่อผู้ใช้</label>
        <input id="login-username" name="username" type="text" autoComplete="username" required data-testid="login-username" />
      </div>
      <div className="form-row">
        <label htmlFor="login-password">รหัสผ่าน</label>
        <input id="login-password" name="password" type="password" autoComplete="current-password" required data-testid="login-password" />
      </div>
      {error && (
        <div className="error" role="alert" data-testid="login-error">
          {error}
        </div>
      )}
      <button type="submit" className="primary" disabled={busy} data-testid="login-submit">
        {busy ? "กำลังเข้าสู่ระบบ…" : "เข้าสู่ระบบ"}
      </button>
    </form>
  );
}
