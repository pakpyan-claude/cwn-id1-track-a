"use client";

export default function LogoutButton() {
  async function logout() {
    try {
      await fetch("/api/auth/logout", { method: "POST" });
    } finally {
      window.location.assign("/login");
    }
  }
  return (
    <button type="button" className="btn-link" data-testid="logout" onClick={logout}>
      ออกจากระบบ
    </button>
  );
}
