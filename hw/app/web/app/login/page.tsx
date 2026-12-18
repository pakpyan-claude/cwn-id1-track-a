import LoginForm from "./LoginForm";

/** /login (FR-01) — public. `?error=1` comes from the no-JS form post fallback of /api/auth/login. */
export default async function LoginPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const sp = await searchParams;
  const initialError = sp.error ? "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง" : null;
  return (
    <div className="card" style={{ maxWidth: 420, margin: "40px auto" }}>
      <h1>เข้าสู่ระบบ CoolerCheck</h1>
      <LoginForm initialError={initialError} />
    </div>
  );
}
