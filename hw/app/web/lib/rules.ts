/**
 * CoolerCheck business rules: R1–R4 and G1–G12 (hw/docs/REQUIREMENTS.md §2).
 *
 * Pure functions only, with no DB, no framework, and no Node-only imports, so the
 * same code runs in API routes, the Dispatcher, server components and unit tests,
 * in both mock and GPU mode (FR-08).
 *
 * BUG_MODE (FR-17): when process.env.BUG_MODE === "1", exactly three rules
 * are wrong at their boundary. Each bug sits at one marked line (search "BUG-"):
 *   BUG-1  statusOf()       R1 line at T = 20
 *   BUG-2  statusOf()       R4 line at T = 45
 *   BUG-3  checkCapacity()  G6 line at P + n = 200
 * With BUG_MODE unset or any other value, every rule is correct.
 *
 * Only erasable TypeScript syntax is used (no enum, namespace or parameter
 * properties), so `node --test` on Node >= 22.18 can load this file directly.
 */

// ---------------------------------------------------------------------------
// BUG_MODE
// ---------------------------------------------------------------------------

/** Read at call time, so a test can toggle it and the web reads the live env. */
export function isBugMode(): boolean {
  return typeof process !== "undefined" && process.env?.BUG_MODE === "1";
}

// ---------------------------------------------------------------------------
// Statuses and G7 priority
// ---------------------------------------------------------------------------

export const STATUSES = ["OK", "WARN", "ALERT", "INVALID", "ERROR"] as const;
export type Status = (typeof STATUSES)[number];

/** Statuses that R1–R4 can produce. ERROR only comes from G5. */
export type RuleStatus = "OK" | "WARN" | "ALERT" | "INVALID";

/** Statuses a reviewer may set or replace (G8). ERROR cannot be overridden. */
export const OVERRIDABLE_STATUSES: readonly RuleStatus[] = ["OK", "WARN", "ALERT", "INVALID"];

/** G7: INVALID > ALERT > WARN > OK (higher number = more severe). */
export const STATUS_PRIORITY: Readonly<Record<RuleStatus, number>> = {
  OK: 0,
  WARN: 1,
  ALERT: 2,
  INVALID: 3,
};

export function isStatus(v: unknown): v is Status {
  return typeof v === "string" && (STATUSES as readonly string[]).includes(v);
}

export function isRuleStatus(v: unknown): v is RuleStatus {
  return typeof v === "string" && Object.prototype.hasOwnProperty.call(STATUS_PRIORITY, v);
}

/** G7: most severe of several candidate statuses. */
export function mostSevere(statuses: readonly RuleStatus[]): RuleStatus {
  if (statuses.length === 0) throw new Error("mostSevere: no statuses");
  return statuses.reduce((a, b) => (STATUS_PRIORITY[b] > STATUS_PRIORITY[a] ? b : a));
}

// ---------------------------------------------------------------------------
// Model output to answer (DESIGN §5 "การแปลงเป็น answer")
// ---------------------------------------------------------------------------

export const CLASSES = ["coca-cola", "fanta", "sprite"] as const;
export type BottleClass = (typeof CLASSES)[number];

export interface Box {
  cls: string;
  conf: number;
  xyxy?: number[];
}

export interface Prediction {
  boxes: Box[];
  conf_threshold: number;
  imgsz?: number;
  model?: string;
}

export interface Answer {
  cola: number;
  fanta: number;
  sprite: number;
}

/**
 * Validate a 200 response body from NGINX/mock-ai. Returns null when the shape
 * is wrong; the Dispatcher counts that as a failed attempt (G5).
 */
export function parsePrediction(body: unknown): Prediction | null {
  if (typeof body !== "object" || body === null) return null;
  const b = body as Record<string, unknown>;
  if (!Array.isArray(b.boxes)) return null;
  if (typeof b.conf_threshold !== "number" || !Number.isFinite(b.conf_threshold)) return null;
  for (const box of b.boxes) {
    if (typeof box !== "object" || box === null) return null;
    const x = box as Record<string, unknown>;
    if (typeof x.cls !== "string") return null;
    if (typeof x.conf !== "number" || !Number.isFinite(x.conf)) return null;
  }
  return body as Prediction;
}

/**
 * Confidence scaled to an integer at 1e-4 resolution. Boxes carry 4 decimals,
 * and decimals are compared as integers (REQUIREMENTS §2), so 0.25 vs 0.2500
 * never fails on float error.
 */
function confUnits(x: number): number {
  return Math.round(x * 10000);
}

/** Count boxes per brand whose conf >= conf_threshold. */
export function countAnswer(pred: Prediction): Answer {
  const thr = confUnits(pred.conf_threshold);
  const out: Answer = { cola: 0, fanta: 0, sprite: 0 };
  for (const box of pred.boxes) {
    if (confUnits(box.conf) < thr) continue;
    if (box.cls === "coca-cola") out.cola += 1;
    else if (box.cls === "fanta") out.fanta += 1;
    else if (box.cls === "sprite") out.sprite += 1;
  }
  return out;
}

// ---------------------------------------------------------------------------
// R1–R4 + G7: statusOf(answer)
// ---------------------------------------------------------------------------

export const R1_OK_MIN_T = 20; // T >= 20 -> OK
export const R1_WARN_MIN_T = 10; // 10 <= T <= 19 -> WARN, T < 10 -> ALERT
export const R3_WARN_MAX_N = 2; // N = 1 or 2 -> at least WARN (N = 0 is R2)
export const R4_MAX_T = 45; // T = 0 or T > 45 -> INVALID

function assertCount(name: string, v: unknown): number {
  if (typeof v !== "number" || !Number.isInteger(v) || v < 0) {
    throw new TypeError(`${name} must be a non-negative integer, got ${String(v)}`);
  }
  return v;
}

/** T = cola + fanta + sprite. */
export function totalOf(a: Answer): number {
  return assertCount("cola", a.cola) + assertCount("fanta", a.fanta) + assertCount("sprite", a.sprite);
}

/** N = min(cola, fanta, sprite). */
export function minOf(a: Answer): number {
  return Math.min(assertCount("cola", a.cola), assertCount("fanta", a.fanta), assertCount("sprite", a.sprite));
}

/**
 * Status of one image (REQUIREMENTS §2.2, evaluation order):
 *   T = 0 or T > 45        -> INVALID  (R4)
 *   else N = 0 or T < 10   -> ALERT    (R2 · R1)
 *   else N <= 2 or T <= 19 -> WARN     (R3 · R1)
 *   else                   -> OK
 * Checking the most severe status first is what makes G7 hold.
 */
export function statusOf(answer: Answer): RuleStatus {
  const T = totalOf(answer);
  const N = minOf(answer);
  const bug = isBugMode();

  // R4. BUG-2: with BUG_MODE=1, T = 45 is also INVALID (T >= 45 instead of T > 45).
  const invalid = bug ? T >= R4_MAX_T : T > R4_MAX_T;
  if (T === 0 || invalid) return "INVALID";

  // R2 · R1 (ALERT band)
  if (N === 0 || T < R1_WARN_MIN_T) return "ALERT";

  // R1. BUG-1: with BUG_MODE=1, OK needs T > 20, so T = 20 becomes WARN.
  const r1Ok = bug ? T > R1_OK_MIN_T : T >= R1_OK_MIN_T;
  // R3 · R1 (WARN band)
  if (N <= R3_WARN_MAX_N || !r1Ok) return "WARN";

  return "OK";
}

// ---------------------------------------------------------------------------
// G1 · G2 · G3: validateBatch(files, urgent), checked before any DB write
// ---------------------------------------------------------------------------

export const BATCH_MIN = 1; // G1
export const BATCH_MAX = 30; // G1
export const URGENT_BATCH_MAX = 5; // G3
export const MAX_FILE_BYTES = 5 * 1024 * 1024; // G2: 5,242,880 accepted, +1 rejected
export const ALLOWED_EXTENSIONS = [".jpg", ".jpeg", ".png"] as const;

export interface BatchFile {
  /** Original filename from the upload. */
  name: string;
  /** Size in bytes of the whole file. */
  size: number;
  /** The file content, or at least its first 8 bytes (used for the magic-byte check). */
  bytes: ArrayLike<number>;
}

export type BatchErrorCode =
  | "G1_EMPTY"
  | "G1_TOO_MANY"
  | "G3_URGENT_TOO_MANY"
  | "G2_TOO_LARGE"
  | "G2_BAD_TYPE";

export type BatchCheck =
  | { ok: true }
  | { ok: false; httpStatus: 400; code: BatchErrorCode; message: string; file?: string };

export type ImageKind = "jpg" | "png";

/** Magic bytes: JPG = FF D8 FF, PNG = 89 50 4E 47 0D 0A 1A 0A. */
export function sniffImage(bytes: ArrayLike<number>): ImageKind | null {
  const b = (i: number) => (i < bytes.length ? bytes[i] : -1);
  if (b(0) === 0xff && b(1) === 0xd8 && b(2) === 0xff) return "jpg";
  if (
    b(0) === 0x89 && b(1) === 0x50 && b(2) === 0x4e && b(3) === 0x47 &&
    b(4) === 0x0d && b(5) === 0x0a && b(6) === 0x1a && b(7) === 0x0a
  ) {
    return "png";
  }
  return null;
}

function extOf(name: string): string {
  const i = name.lastIndexOf(".");
  return i < 0 ? "" : name.slice(i).toLowerCase();
}

/**
 * G1 (1–30 images), G3 (urgent <= 5), G2 (each image is JPG/PNG <= 5 MB).
 * Any failure rejects the whole batch. G6 is a separate check (checkCapacity)
 * because it needs P from the DB under the advisory lock.
 */
export function validateBatch(files: readonly BatchFile[], urgent: boolean): BatchCheck {
  const n = files.length;
  if (n < BATCH_MIN) {
    return { ok: false, httpStatus: 400, code: "G1_EMPTY", message: "กรุณาเลือกภาพอย่างน้อย 1 ภาพ" };
  }
  if (n > BATCH_MAX) {
    return {
      ok: false,
      httpStatus: 400,
      code: "G1_TOO_MANY",
      message: `ส่งได้ครั้งละไม่เกิน ${BATCH_MAX} ภาพ (เลือกมา ${n} ภาพ)`,
    };
  }
  if (urgent && n > URGENT_BATCH_MAX) {
    return {
      ok: false,
      httpStatus: 400,
      code: "G3_URGENT_TOO_MANY",
      message: `ชุดด่วนมีได้ไม่เกิน ${URGENT_BATCH_MAX} ภาพ (เลือกมา ${n} ภาพ)`,
    };
  }
  for (const f of files) {
    const ext = extOf(f.name);
    const kind = sniffImage(f.bytes);
    if (!(ALLOWED_EXTENSIONS as readonly string[]).includes(ext) || kind === null) {
      return {
        ok: false,
        httpStatus: 400,
        code: "G2_BAD_TYPE",
        message: `ไฟล์ ${f.name} ไม่ใช่ภาพ JPG หรือ PNG`,
        file: f.name,
      };
    }
    if (!Number.isFinite(f.size) || f.size > MAX_FILE_BYTES) {
      return {
        ok: false,
        httpStatus: 400,
        code: "G2_TOO_LARGE",
        message: `ไฟล์ ${f.name} มีขนาด ${f.size} ไบต์ เกิน ${MAX_FILE_BYTES} ไบต์ (5 MB)`,
        file: f.name,
      };
    }
  }
  return { ok: true };
}

// ---------------------------------------------------------------------------
// G4: urgent 4 : normal 1 (Dispatcher picks one group per call)
// ---------------------------------------------------------------------------

export const URGENT_STREAK_MAX = 4;

export type PickGroup = { group: "urgent" | "normal"; urgentStreak: number } | { group: null; urgentStreak: number };

/**
 * Pick the group to take the next item from, given dispatcher_state.urgent_streak.
 * Urgent goes first, but while a normal item is waiting, at most 4 urgent items
 * in a row. When no normal item is waiting, urgent items have no limit.
 */
export function pickGroup(hasUrgent: boolean, hasNormal: boolean, urgentStreak: number): PickGroup {
  if (hasUrgent && (urgentStreak < URGENT_STREAK_MAX || !hasNormal)) {
    return { group: "urgent", urgentStreak: urgentStreak + 1 };
  }
  if (hasNormal) return { group: "normal", urgentStreak: 0 };
  return { group: null, urgentStreak };
}

// ---------------------------------------------------------------------------
// G5: retry, at most 3 attempts in total
// ---------------------------------------------------------------------------

export const MAX_ATTEMPTS = 3;
export const RETRY_DELAY_MS = 500;
/**
 * Per-attempt deadline. BR-G5: a reply at 59 s or 60 s succeeds, and 61 s is a timeout.
 * Aborting at 60.5 s leaves margin on both sides of the 60 s line.
 */
export const ATTEMPT_TIMEOUT_MS = 60_500;

/** After a failed attempt number `attempts` (1-based): retry or finish as ERROR. */
export function afterFailure(attempts: number): "retry" | "error" {
  return attempts < MAX_ATTEMPTS ? "retry" : "error";
}

// ---------------------------------------------------------------------------
// G6: capacity 200 for normal batches -> 429 + Retry-After
// ---------------------------------------------------------------------------

export const PENDING_CAP = 200;

export type CapacityCheck = { ok: true } | { ok: false; httpStatus: 429; retryAfter: number; message: string };

/** Retry-After = max(60, ceil((P + n - 200) / 8) * 60) seconds, in integer arithmetic. */
export function retryAfterSeconds(P: number, n: number): number {
  const excess = P + n - PENDING_CAP;
  const blocks = excess > 0 ? Math.floor((excess + 7) / 8) : 0;
  return Math.max(60, blocks * 60);
}

/**
 * G6. P = normal items in QUEUED or PROCESSING system-wide (count it inside the
 * transaction that holds pg_advisory_xact_lock). A normal batch of n is accepted
 * when P + n <= 200. Urgent batches are never limited by this rule.
 */
export function checkCapacity(P: number, n: number, urgent: boolean): CapacityCheck {
  if (urgent) return { ok: true };
  // BUG-3: with BUG_MODE=1, accept only when P + n < 200, so P + n = 200 gets 429.
  const accept = isBugMode() ? P + n < PENDING_CAP : P + n <= PENDING_CAP;
  if (accept) return { ok: true };
  const retryAfter = retryAfterSeconds(P, n);
  return {
    ok: false,
    httpStatus: 429,
    retryAfter,
    message: `งานปกติที่ค้างอยู่ ${P} ภาพ รวมกับชุดนี้ ${n} ภาพ เกิน ${PENDING_CAP} ภาพ · โปรดลองใหม่ใน ${retryAfter} วินาที`,
  };
}

// ---------------------------------------------------------------------------
// G8: override (reviewer only, reason >= 10 code points after trim)
// ---------------------------------------------------------------------------

export const OVERRIDE_REASON_MIN = 10;

/** Length in Unicode code points after trimming (Thai vowels and tone marks count 1 each). */
export function reasonLength(reason: string): number {
  return Array.from(reason.trim()).length;
}

export type OverrideCheck =
  | { ok: true; reason: string }
  | { ok: false; httpStatus: 400 | 403; message: string };

export function validateOverride(input: {
  role: Role | null | undefined;
  oldStatus: unknown;
  newStatus: unknown;
  reason: unknown;
}): OverrideCheck {
  if (!can(input.role, "override")) {
    return { ok: false, httpStatus: 403, message: "เฉพาะผู้ตรวจทานเท่านั้นที่แก้ผลได้" };
  }
  if (!isRuleStatus(input.oldStatus)) {
    return { ok: false, httpStatus: 400, message: "รายการนี้ยังไม่มีผล หรือเป็น ERROR ซึ่งแก้ไม่ได้ ให้ส่งภาพใหม่" };
  }
  if (!isRuleStatus(input.newStatus)) {
    return { ok: false, httpStatus: 400, message: "สถานะใหม่ต้องเป็น OK · WARN · ALERT หรือ INVALID" };
  }
  if (input.newStatus === input.oldStatus) {
    return { ok: false, httpStatus: 400, message: "สถานะใหม่ต้องต่างจากสถานะปัจจุบัน" };
  }
  const reason = typeof input.reason === "string" ? input.reason : "";
  const len = reasonLength(reason);
  if (len < OVERRIDE_REASON_MIN) {
    return {
      ok: false,
      httpStatus: 400,
      message: `เหตุผลต้องยาวอย่างน้อย ${OVERRIDE_REASON_MIN} ตัวอักษร (ตอนนี้ ${len} ตัวอักษร)`,
    };
  }
  return { ok: true, reason: reason.trim() };
}

// ---------------------------------------------------------------------------
// G9 · G10 · G11: daily report
// ---------------------------------------------------------------------------

export interface DailyCounts {
  ok: number;
  warn: number;
  alert: number;
  invalid: number;
  error: number;
}

/**
 * G9 in tenths of a percent, rounding half up with integers only:
 *   floor((2000 * ok + den) / (2 * den)), den = ok + warn + alert.
 * Returns null when den = 0 (shown as "NA"). INVALID and ERROR are not counted.
 * Example: 1/16 -> floor(2016/32) = 63 -> "6.3".
 */
export function okRateTenths(c: Pick<DailyCounts, "ok" | "warn" | "alert">): number | null {
  const ok = assertCount("ok", c.ok);
  const den = ok + assertCount("warn", c.warn) + assertCount("alert", c.alert);
  if (den === 0) return null;
  return Math.floor((2000 * ok + den) / (2 * den));
}

/** G9 display value: "60.0", "6.3", or "NA". */
export function okRate(c: Pick<DailyCounts, "ok" | "warn" | "alert">): string {
  return formatTenths(okRateTenths(c));
}

export function formatTenths(t: number | null): string {
  if (t === null) return "NA";
  return `${Math.floor(t / 10)}.${t % 10}`;
}

export const OK_RATE_RED_BELOW_TENTHS = 600; // G10: < 60.0 -> red

/** G10: red only when the rate exists and is strictly below 60.0. */
export function okRateAlert(c: Pick<DailyCounts, "ok" | "warn" | "alert">): "red" | "none" {
  const t = okRateTenths(c);
  return t !== null && t < OK_RATE_RED_BELOW_TENTHS ? "red" : "none";
}

/** total = OK + WARN + ALERT + INVALID + ERROR. */
export function totalCount(c: DailyCounts): number {
  return c.ok + c.warn + c.alert + c.invalid + c.error;
}

export interface ReportRow extends DailyCounts {
  date: string;
  unit: string;
  total: number;
  okRate: string;
  alertColor: "red" | "none";
}

export function reportRow(date: string, unit: string, c: DailyCounts): ReportRow {
  return {
    date,
    unit,
    ok: c.ok,
    warn: c.warn,
    alert: c.alert,
    invalid: c.invalid,
    error: c.error,
    total: totalCount(c),
    okRate: okRate(c),
    alertColor: okRateAlert(c),
  };
}

/** Tally final statuses (after overrides) into DailyCounts. Non-final values are ignored. */
export function tally(statuses: Iterable<string | null | undefined>): DailyCounts {
  const c: DailyCounts = { ok: 0, warn: 0, alert: 0, invalid: 0, error: 0 };
  for (const s of statuses) {
    if (s === "OK") c.ok += 1;
    else if (s === "WARN") c.warn += 1;
    else if (s === "ALERT") c.alert += 1;
    else if (s === "INVALID") c.invalid += 1;
    else if (s === "ERROR") c.error += 1;
  }
  return c;
}

/** G11: CSV columns in this exact order. */
export const CSV_HEADER = "date,unit,total,ok,warn,alert,invalid,error,ok_rate";

export function csvLine(r: ReportRow): string {
  return [r.date, r.unit, r.total, r.ok, r.warn, r.alert, r.invalid, r.error, r.okRate].join(",");
}

/** Header plus one line per row, "\n"-separated, with a trailing newline. */
export function toCsv(rows: readonly ReportRow[]): string {
  return [CSV_HEADER, ...rows.map(csvLine)].join("\n") + "\n";
}

// ---------------------------------------------------------------------------
// G9: the day of an item is its submit date in Asia/Bangkok (UTC+7, no DST)
// ---------------------------------------------------------------------------

const BANGKOK_OFFSET_MS = 7 * 60 * 60 * 1000;

/** dayOf("2026-12-19T16:59:59Z") = "2026-12-19" · dayOf("2026-12-19T17:00:00Z") = "2026-12-20". */
export function dayOf(createdAt: Date | string | number): string {
  const ms = new Date(createdAt).getTime();
  if (Number.isNaN(ms)) throw new TypeError(`dayOf: invalid date ${String(createdAt)}`);
  return new Date(ms + BANGKOK_OFFSET_MS).toISOString().slice(0, 10);
}

/** Today's date in Asia/Bangkok (default value of report-date). */
export function todayBangkok(now: Date = new Date()): string {
  return dayOf(now);
}

export function isDay(s: unknown): s is string {
  return typeof s === "string" && /^\d{4}-\d{2}-\d{2}$/.test(s) && dayOfUtcMidnight(s) !== null;
}

function dayOfUtcMidnight(day: string): number | null {
  const ms = Date.parse(`${day}T00:00:00Z`);
  if (Number.isNaN(ms)) return null;
  return new Date(ms).toISOString().slice(0, 10) === day ? ms : null;
}

/** [start, end) in UTC of a Bangkok day, for `created_at >= $1 AND created_at < $2`. */
export function bangkokDayRangeUtc(day: string): { start: Date; end: Date } {
  const ms = dayOfUtcMidnight(day);
  if (ms === null) throw new TypeError(`bangkokDayRangeUtc: invalid day ${day}`);
  const start = ms - BANGKOK_OFFSET_MS;
  return { start: new Date(start), end: new Date(start + 24 * 60 * 60 * 1000) };
}

// ---------------------------------------------------------------------------
// G12: permissions
// ---------------------------------------------------------------------------

export type Role = "staff" | "reviewer" | "admin";
export type Action = "submit" | "viewResults" | "override" | "viewReport" | "viewTelemetry";

const PERMISSIONS: Readonly<Record<Role, readonly Action[]>> = {
  staff: ["submit", "viewResults"], // results of their own unit only
  reviewer: ["viewResults", "override", "viewReport"], // all units
  admin: ["viewTelemetry"], // /telemetry only
};

export function can(role: Role | null | undefined, action: Action): boolean {
  if (!role || !Object.prototype.hasOwnProperty.call(PERMISSIONS, role)) return false;
  return PERMISSIONS[role].includes(action);
}

/** Page path -> action it needs. Pages not listed here (e.g. /login) are public. */
export const PAGE_ACTIONS: Readonly<Record<string, Action>> = {
  "/submit": "submit",
  "/results": "viewResults",
  "/report": "viewReport",
  "/telemetry": "viewTelemetry",
};

/** null = public page; otherwise whether this role may open it (else redirect to /login). */
export function pageAllowed(role: Role | null | undefined, path: string): boolean | null {
  const base = "/" + (path.split(/[?#]/)[0].split("/")[1] ?? "");
  const action = PAGE_ACTIONS[base];
  if (!action) return null;
  return can(role, action);
}

export interface SessionUser {
  role: Role;
  unit: string | null;
}

/**
 * Unit filter for /results: staff -> their unit, reviewer -> null (all units),
 * anyone else -> undefined (forbidden).
 */
export function resultsUnitScope(user: SessionUser | null | undefined): string | null | undefined {
  if (!user || !can(user.role, "viewResults")) return undefined;
  if (user.role === "reviewer") return null;
  return user.unit ?? undefined;
}

/** Whether this user may see an item of `unit`. */
export function canSeeUnit(user: SessionUser | null | undefined, unit: string): boolean {
  const scope = resultsUnitScope(user);
  if (scope === undefined) return false;
  return scope === null || scope === unit;
}
