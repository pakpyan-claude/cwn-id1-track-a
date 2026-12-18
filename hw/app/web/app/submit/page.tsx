/**
 * /submit — ส่งงาน (FR-02 · FR-03 · US staff · DESIGN 7.4)
 *   data-testid: submit-files (input type=file multiple accept=".jpg,.jpeg,.png") · submit-urgent ·
 *                submit-send · submit-error
 * Only roles allowed to "submit" (staff) may open it; others go back to /login (G12).
 * G1 · G2 · G3 · G6 are checked only by POST /api/batches (lib/rules.ts), never in the browser,
 * so the page shows exactly what the API decided (including BUG_MODE=1 behaviour).
 */
import { requirePage } from "../_lib/auth";
import SubmitForm from "./SubmitForm";
import { BATCH_MAX, MAX_FILE_BYTES, URGENT_BATCH_MAX } from "@/lib/rules";

export const dynamic = "force-dynamic";

export default async function SubmitPage() {
  const user = await requirePage("/submit");
  return (
    <>
      <h1>ส่งงานตรวจตู้แช่ · หน่วยงาน {user.unit ?? "—"}</h1>
      <div className="card">
        <p className="muted">
          เลือกภาพ .jpg .jpeg .png ได้ครั้งละ 1–{BATCH_MAX} ภาพ (ชุดด่วนไม่เกิน {URGENT_BATCH_MAX} ภาพ) ·
          แต่ละไฟล์ไม่เกิน {(MAX_FILE_BYTES / 1024 / 1024).toFixed(0)} MB · ผิดข้อใดข้อหนึ่ง ระบบปฏิเสธทั้งชุด
        </p>
        <SubmitForm />
      </div>
    </>
  );
}
