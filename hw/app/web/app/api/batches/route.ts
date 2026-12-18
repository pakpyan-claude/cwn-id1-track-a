/**
 * POST /api/batches — submit one batch (FR-02 · FR-03 · FR-04 · DESIGN §3, §6).
 *
 * Request: multipart/form-data
 *   files   1–30 image files (field name `files`; `file` is accepted too)
 *   urgent  "true" | "1" | "on" | "yes" → urgent batch (anything else / missing → normal)
 *
 * Order of checks (any failure rejects the whole batch, nothing is written):
 *   G12  role must be allowed to submit (staff)                → 403
 *   G1 · G3 · G2  validateBatch() from lib/rules.ts            → 400
 *   G6   under pg_advisory_xact_lock(6006): checkCapacity()     → 429 + Retry-After
 * Then INSERT batch + items (state QUEUED) in the same transaction → 201.
 *
 * GET /api/batches — the caller's recent batches (staff: own unit) with item progress.
 */
import { Abort, pool, withTx } from "@/lib/pg";
import { apiError, isTruthyFlag, json, requireAction } from "@/lib/api";
import { checkCapacity, validateBatch, type BatchFile } from "@/lib/rules";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

/** Same key in DESIGN §6 G6: every batch admission is serialized on this lock. */
const G6_LOCK_KEY = 6006;

interface Upload {
  name: string;
  bytes: Buffer;
}

export async function POST(req: Request): Promise<Response> {
  const user = await requireAction(req, "submit");
  if (user instanceof Response) return user;
  if (!user.unit) return apiError(403, "NO_UNIT", "บัญชีนี้ไม่มีหน่วยงาน จึงส่งงานไม่ได้");

  let form: FormData;
  try {
    form = await req.formData();
  } catch {
    return apiError(400, "BAD_FORM", "คำขอต้องเป็น multipart/form-data ที่มีไฟล์ในช่อง files");
  }

  const urgent = isTruthyFlag(form.get("urgent"));
  const entries = [...form.getAll("files"), ...form.getAll("file")];
  // A non-file value in `files` is still counted, so G2 rejects it instead of it being silently dropped.
  const uploads: Upload[] = [];
  for (const e of entries) {
    if (typeof e === "string") {
      uploads.push({ name: "(ไม่ใช่ไฟล์)", bytes: Buffer.alloc(0) });
    } else {
      uploads.push({ name: cleanName(e.name), bytes: Buffer.from(await e.arrayBuffer()) });
    }
  }

  // G1 · G3 · G2 — before touching the database.
  const files: BatchFile[] = uploads.map((u) => ({ name: u.name, size: u.bytes.length, bytes: u.bytes }));
  const check = validateBatch(files, urgent);
  if (!check.ok) {
    return json({ error: check.message, code: check.code, file: check.file ?? null }, check.httpStatus);
  }

  const n = uploads.length;
  const unit = user.unit;
  try {
    const created = await withTx(async (c) => {
      await c.query("SELECT pg_advisory_xact_lock($1)", [G6_LOCK_KEY]);

      // G6: P = normal items QUEUED or PROCESSING, system-wide.
      const pRes = await c.query<{ p: string }>(
        "SELECT count(*) AS p FROM items WHERE urgent = false AND state IN ('QUEUED','PROCESSING')",
      );
      const P = Number(pRes.rows[0].p);
      const cap = checkCapacity(P, n, urgent);
      if (!cap.ok) {
        throw new Abort(
          json(
            { error: cap.message, code: "G6_CAPACITY", retryAfter: cap.retryAfter, pending: P, n },
            cap.httpStatus,
            { "Retry-After": String(cap.retryAfter) },
          ),
        );
      }

      const b = await c.query<{ id: number; created_at: Date }>(
        // clock_timestamp() is read after the lock, so created_at follows admission order (G4 "เรียงตามเวลาที่รับ").
        "INSERT INTO batches (user_id, unit, urgent, created_at) VALUES ($1, $2, $3, clock_timestamp()) RETURNING id, created_at",
        [user.id, unit, urgent],
      );
      const batchId = b.rows[0].id;
      const createdAt = b.rows[0].created_at;

      // One multi-row INSERT; every item shares the batch's created_at so G4 orders by submit time then id.
      const values: unknown[] = [];
      const tuples: string[] = [];
      uploads.forEach((u, i) => {
        const k = values.length;
        tuples.push(`($${k + 1}, $${k + 2}, $${k + 3}, $${k + 4}, $${k + 5}, $${k + 6}, 'QUEUED', $${k + 7})`);
        values.push(batchId, i + 1, u.name, u.bytes, unit, urgent, createdAt);
      });
      const items = await c.query<{ id: string; item_no: number; filename: string }>(
        `INSERT INTO items (batch_id, item_no, filename, image, unit, urgent, state, created_at)
         VALUES ${tuples.join(", ")}
         RETURNING id, item_no, filename`,
        values,
      );
      return {
        batchId,
        createdAt,
        items: items.rows
          .map((r) => ({ id: Number(r.id), itemNo: r.item_no, filename: r.filename }))
          .sort((a, b2) => a.itemNo - b2.itemNo),
      };
    });

    return json(
      {
        ok: true,
        batchId: created.batchId,
        unit,
        urgent,
        count: n,
        createdAt: created.createdAt,
        items: created.items,
        message: `รับชุดแล้ว ${n} ภาพ${urgent ? " (ด่วน)" : ""}`,
      },
      201,
    );
  } catch (e) {
    if (e instanceof Abort) return e.response;
    console.error("[api/batches] insert failed:", e);
    return apiError(500, "DB_ERROR", "บันทึกชุดไม่สำเร็จ โปรดลองใหม่");
  }
}

export async function GET(req: Request): Promise<Response> {
  const user = await requireAction(req, "submit");
  if (user instanceof Response) return user;

  const r = await pool().query<{
    id: number;
    unit: string;
    urgent: boolean;
    created_at: Date;
    username: string;
    total: string;
    done: string;
  }>(
    `SELECT b.id, b.unit, b.urgent, b.created_at, u.username,
            count(i.id) AS total,
            count(i.id) FILTER (WHERE i.state = 'DONE') AS done
       FROM batches b
       JOIN users u ON u.id = b.user_id
       LEFT JOIN items i ON i.batch_id = b.id
      WHERE b.unit = $1
      GROUP BY b.id, u.username
      ORDER BY b.created_at DESC, b.id DESC
      LIMIT 50`,
    [user.unit],
  );
  return json({
    batches: r.rows.map((b) => ({
      id: b.id,
      unit: b.unit,
      urgent: b.urgent,
      createdAt: b.created_at,
      submittedBy: b.username,
      total: Number(b.total),
      done: Number(b.done),
    })),
  });
}

/** Keep only the base name (some clients send a path) and drop control characters. */
function cleanName(name: string): string {
  const base = name.split(/[\\/]/).pop() ?? name;
  // eslint-disable-next-line no-control-regex
  const clean = base.replace(/[\u0000-\u001f\u007f]/g, "").trim();
  return clean || "unnamed";
}
