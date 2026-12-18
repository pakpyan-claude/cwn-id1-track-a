/**
 * POST /api/items/:id/override (FR-10 · G8 · G12)
 *   body JSON {"status": "OK|WARN|ALERT|INVALID", "reason": "≥ 10 code points after trim"}
 *   (`newStatus` is accepted as an alias of `status`)
 *   200 {"ok":true,"item":{id,status,originalStatus},"override":{…}}
 *   403 not a reviewer (checked first, even for a missing item) · 404 no item · 400 rule violation (validateOverride)
 * The item row is locked FOR UPDATE; `original_status` keeps the system's first status forever.
 *
 * GET /api/items/:id/override → override history (newest first) for anyone who may see the item.
 */
import { Abort, pool, withTx } from "@/lib/pg";
import { apiError, json, parseId, requireAction } from "@/lib/api";
import { canSeeUnit, validateOverride } from "@/lib/rules";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type Ctx = { params: Promise<{ id: string }> };

export async function POST(req: Request, ctx: Ctx): Promise<Response> {
  const user = await requireAction(req, "override");
  if (user instanceof Response) return user;

  const id = parseId((await ctx.params).id);
  if (id === null) return apiError(404, "NOT_FOUND", "ไม่พบรายการ");

  let body: { status?: unknown; newStatus?: unknown; reason?: unknown };
  try {
    const ctype = req.headers.get("content-type") ?? "";
    if (ctype.includes("application/json")) {
      body = (await req.json()) as typeof body;
    } else {
      const f = await req.formData();
      body = { status: f.get("status") ?? f.get("newStatus"), reason: f.get("reason") };
    }
  } catch {
    return apiError(400, "BAD_BODY", "รูปแบบคำขอไม่ถูกต้อง");
  }
  const newStatus = body.status ?? body.newStatus;

  try {
    const out = await withTx(async (c) => {
      const r = await c.query<{ id: string; state: string; status: string | null; original_status: string | null }>(
        "SELECT id, state, status, original_status FROM items WHERE id = $1 FOR UPDATE",
        [id],
      );
      const item = r.rows[0];
      if (!item) throw new Abort(apiError(404, "NOT_FOUND", "ไม่พบรายการ"));

      const v = validateOverride({
        role: user.role,
        oldStatus: item.state === "DONE" ? item.status : null,
        newStatus,
        reason: body.reason,
      });
      if (!v.ok) throw new Abort(apiError(v.httpStatus, "G8_REJECTED", v.message));

      const o = await c.query<{ id: string; created_at: Date }>(
        `INSERT INTO overrides (item_id, old_status, new_status, reason, reviewer_id)
         VALUES ($1, $2, $3, $4, $5) RETURNING id, created_at`,
        [id, item.status, newStatus, v.reason, user.id],
      );
      const u = await c.query<{ status: string; original_status: string }>(
        `UPDATE items SET status = $2, original_status = COALESCE(original_status, $3)
          WHERE id = $1 RETURNING status, original_status`,
        [id, newStatus, item.status],
      );
      return {
        item: { id, status: u.rows[0].status, originalStatus: u.rows[0].original_status },
        override: {
          id: Number(o.rows[0].id),
          oldStatus: item.status,
          newStatus,
          reason: v.reason,
          reviewer: user.username,
          at: o.rows[0].created_at,
        },
      };
    });
    return json({ ok: true, ...out });
  } catch (e) {
    if (e instanceof Abort) return e.response;
    console.error("[api/override] failed:", e);
    return apiError(500, "DB_ERROR", "บันทึกการแก้ผลไม่สำเร็จ โปรดลองใหม่");
  }
}

export async function GET(req: Request, ctx: Ctx): Promise<Response> {
  const user = await requireAction(req, "viewResults");
  if (user instanceof Response) return user;
  const id = parseId((await ctx.params).id);
  if (id === null) return apiError(404, "NOT_FOUND", "ไม่พบรายการ");

  const it = await pool().query<{ unit: string; status: string | null; original_status: string | null }>(
    "SELECT unit, status, original_status FROM items WHERE id = $1",
    [id],
  );
  if (!it.rows[0]) return apiError(404, "NOT_FOUND", "ไม่พบรายการ");
  if (!canSeeUnit(user, it.rows[0].unit)) return apiError(403, "FORBIDDEN", "ไม่มีสิทธิ์ดูรายการนี้");

  const h = await pool().query(
    `SELECT o.id, o.old_status, o.new_status, o.reason, o.created_at, u.username
       FROM overrides o JOIN users u ON u.id = o.reviewer_id
      WHERE o.item_id = $1 ORDER BY o.created_at DESC, o.id DESC`,
    [id],
  );
  return json({
    item: { id, status: it.rows[0].status, originalStatus: it.rows[0].original_status ?? it.rows[0].status },
    history: h.rows.map((r) => ({
      id: Number(r.id),
      oldStatus: r.old_status,
      newStatus: r.new_status,
      reason: r.reason,
      reviewer: r.username,
      at: r.created_at,
    })),
  });
}
