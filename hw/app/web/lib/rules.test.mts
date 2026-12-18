// Unit tests for web/lib/rules.ts. No dependencies (node:test + type stripping, Node >= 22.18).
//   cd web && node --test lib/rules.test.mts
// The .mts extension keeps this file outside Next.js's `**/*.ts` type-check glob,
// because the `./rules.ts` import specifier is only valid for Node's type stripping.
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import {
  statusOf,
  validateBatch,
  checkCapacity,
  retryAfterSeconds,
  okRate,
  okRateTenths,
  okRateAlert,
  reportRow,
  toCsv,
  CSV_HEADER,
  dayOf,
  bangkokDayRangeUtc,
  reasonLength,
  validateOverride,
  pickGroup,
  afterFailure,
  countAnswer,
  parsePrediction,
  mostSevere,
  can,
  pageAllowed,
  canSeeUnit,
  resultsUnitScope,
  tally,
  MAX_FILE_BYTES,
  type BatchFile,
} from "./rules.ts";

function withBugMode<T>(value: "0" | "1" | undefined, fn: () => T): T {
  const prev = process.env.BUG_MODE;
  if (value === undefined) delete process.env.BUG_MODE;
  else process.env.BUG_MODE = value;
  try {
    return fn();
  } finally {
    if (prev === undefined) delete process.env.BUG_MODE;
    else process.env.BUG_MODE = prev;
  }
}

// ---------------------------------------------------------------- TEST-DATA §1
// [test case, cola, fanta, sprite, expected status]
const SECTION1: Array<[string, number, number, number, string]> = [
  ["TC-R1-1", 3, 3, 3, "ALERT"],
  ["TC-R1-2", 4, 3, 3, "WARN"],
  ["TC-R1-3", 5, 3, 3, "WARN"],
  ["TC-R1-4", 7, 6, 6, "WARN"],
  ["TC-R1-5", 8, 6, 6, "OK"],
  ["TC-R1-6", 9, 6, 6, "OK"],
  ["TC-R2-1", 12, 12, 0, "ALERT"],
  ["TC-R3-1", 12, 12, 1, "WARN"],
  ["TC-R3-2", 12, 12, 2, "WARN"],
  ["TC-R3-3", 12, 12, 3, "OK"],
  ["TC-R3-4", 12, 12, 4, "OK"],
  ["TC-R4-1", 0, 0, 0, "INVALID"],
  ["TC-R4-2", 1, 0, 0, "ALERT"],
  ["TC-R4-3", 1, 1, 0, "ALERT"],
  ["TC-R4-4", 20, 18, 6, "OK"],
  ["TC-R4-5", 20, 19, 6, "OK"],
  ["TC-R4-6", 20, 20, 6, "INVALID"],
  ["TC-PRI-1", 0, 0, 0, "INVALID"],
  ["TC-PRI-2", 30, 15, 1, "INVALID"],
  ["TC-PRI-3", 3, 3, 3, "ALERT"],
  ["TC-MOCK-1", 8, 8, 8, "OK"],
  ["TC-MOCK-2", 9, 7, 5, "OK"],
  ["TC-MOCK-3", 9, 7, 5, "OK"],
];

// BUGS-SECRET: under BUG_MODE=1, only these rows change.
const BUGGED: Record<string, string> = { "TC-R1-5": "WARN", "TC-R4-5": "INVALID" };

for (const mode of [undefined, "0"] as const) {
  test(`§1 statusOf: every boundary is correct (BUG_MODE=${mode ?? "unset"})`, () => {
    withBugMode(mode, () => {
      for (const [tc, cola, fanta, sprite, want] of SECTION1) {
        assert.equal(statusOf({ cola, fanta, sprite }), want, tc);
      }
    });
  });
}

test("§1 statusOf with BUG_MODE=1: only TC-R1-5 (T 20) and TC-R4-5 (T 45) are wrong", () => {
  withBugMode("1", () => {
    const wrong: string[] = [];
    for (const [tc, cola, fanta, sprite, want] of SECTION1) {
      const got = statusOf({ cola, fanta, sprite });
      assert.equal(got, BUGGED[tc] ?? want, tc);
      if (got !== want) wrong.push(tc);
    }
    assert.deepEqual(wrong, ["TC-R1-5", "TC-R4-5"]);
  });
});

test("§1 matches hw/docs/TEST-DATA.md row for row (when the doc is present)", (t) => {
  const here = dirname(fileURLToPath(import.meta.url));
  // container workspace: <root>/hw/docs ; exam repo: hw/app/web/lib -> hw/docs
  const doc = [join(here, "..", "..", "hw", "docs", "TEST-DATA.md"), join(here, "..", "..", "..", "docs", "TEST-DATA.md")].find((p) => existsSync(p));
  if (!doc) {
    t.skip("hw/docs/TEST-DATA.md not found");
    return;
  }
  const text = readFileSync(doc, "utf8");
  const sec = text.split(/^## /m).find((s) => s.startsWith("1."));
  assert.ok(sec, "section 1 not found");
  const rows = [...sec.matchAll(/^\| (TC-[A-Z0-9-]+) \|[^|]*\|[^|0-9]*(\d+) · (\d+) · (\d+)[^|]*\|.*\| `([A-Z]+)` \|$/gm)];
  assert.equal(rows.length, SECTION1.length, "row count differs from the doc");
  withBugMode("0", () => {
    for (const m of rows) {
      const [, tc, a, f, s, want] = m;
      assert.equal(statusOf({ cola: +a, fanta: +f, sprite: +s }), want, tc);
      assert.ok(SECTION1.some((r) => r[0] === tc), `${tc} missing from SECTION1`);
    }
  });
});

test("statusOf: three-point boundaries of BR-R1..R4 and G7", () => {
  withBugMode("0", () => {
    // R1 line T = 10 / T = 20 (with N >= 3)
    assert.equal(statusOf({ cola: 3, fanta: 3, sprite: 3 }), "ALERT");
    assert.equal(statusOf({ cola: 4, fanta: 3, sprite: 3 }), "WARN");
    assert.equal(statusOf({ cola: 7, fanta: 6, sprite: 6 }), "WARN");
    assert.equal(statusOf({ cola: 8, fanta: 6, sprite: 6 }), "OK");
    // R4 at T = 45/46 with N = 0 is still INVALID (G7)
    assert.equal(statusOf({ cola: 46, fanta: 0, sprite: 0 }), "INVALID");
    assert.equal(statusOf({ cola: 45, fanta: 0, sprite: 0 }), "ALERT");
    assert.equal(mostSevere(["OK", "WARN", "INVALID", "ALERT"]), "INVALID");
    assert.equal(mostSevere(["OK", "WARN"]), "WARN");
  });
  assert.throws(() => statusOf({ cola: -1, fanta: 3, sprite: 3 }), TypeError);
  assert.throws(() => statusOf({ cola: 1.5, fanta: 3, sprite: 3 }), TypeError);
});

test("countAnswer: conf >= conf_threshold, compared as integers", () => {
  const pred = parsePrediction({
    boxes: [
      { cls: "coca-cola", conf: 0.9134, xyxy: [0, 0, 1, 1] },
      { cls: "coca-cola", conf: 0.25, xyxy: [0, 0, 1, 1] }, // = threshold -> counted
      { cls: "fanta", conf: 0.2499, xyxy: [0, 0, 1, 1] }, // below -> not counted
      { cls: "sprite", conf: 0.2210, xyxy: [0, 0, 1, 1] },
      { cls: "sprite", conf: 0.3, xyxy: [0, 0, 1, 1] },
      { cls: "pepsi", conf: 0.99, xyxy: [0, 0, 1, 1] }, // unknown class ignored
    ],
    conf_threshold: 0.25,
    imgsz: 960,
    model: "trained",
  });
  assert.ok(pred);
  assert.deepEqual(countAnswer(pred), { cola: 2, fanta: 0, sprite: 1 });
  assert.deepEqual(
    countAnswer({ boxes: [{ cls: "fanta", conf: 0.1 + 0.2 }], conf_threshold: 0.3 }),
    { cola: 0, fanta: 1, sprite: 0 },
  );
  assert.equal(parsePrediction({ boxes: "x", conf_threshold: 0.25 }), null);
  assert.equal(parsePrediction({ boxes: [] }), null);
  assert.equal(parsePrediction({ boxes: [{ cls: "fanta" }], conf_threshold: 0.25 }), null);
  assert.equal(parsePrediction(null), null);
});

// ---------------------------------------------------------------- TEST-DATA §2
const JPG_HEAD = [0xff, 0xd8, 0xff, 0xe0, 0x00, 0x10, 0x4a, 0x46];
const PNG_HEAD = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];
const GIF_HEAD = [...Buffer.from("GIF89a"), 0x01, 0x00];
const TXT_HEAD = [...Buffer.from("hello, not an image")];

const jpg = (name: string, size = 50_000): BatchFile => ({ name, size, bytes: Uint8Array.from(JPG_HEAD) });
const png = (name: string, size = 50_000): BatchFile => ({ name, size, bytes: Uint8Array.from(PNG_HEAD) });
const many = (n: number, prefix = "g1"): BatchFile[] =>
  Array.from({ length: n }, (_, i) => jpg(`${prefix}_${String(i + 1).padStart(2, "0")}_a8_f6_s6.jpg`));

function section2(): void {
  // G1
  assert.equal(validateBatch(many(29), false).ok, true, "TC-G1-1");
  assert.equal(validateBatch(many(30), false).ok, true, "TC-G1-2");
  const g13 = validateBatch(many(31), false);
  assert.equal(g13.ok, false, "TC-G1-3");
  if (!g13.ok) assert.equal(g13.code, "G1_TOO_MANY");
  const g14 = validateBatch([], false);
  assert.equal(g14.ok, false, "TC-G1-4");
  if (!g14.ok) assert.equal(g14.code, "G1_EMPTY");
  assert.equal(validateBatch([jpg("a8_f6_s6.jpg")], false).ok, true, "TC-G1-5");
  assert.equal(validateBatch(many(2), false).ok, true, "G1 lower bound 2");

  // G2 size
  assert.equal(validateBatch([jpg("size_5242879_a8_f6_s6.jpg", 5_242_879)], false).ok, true, "TC-G2-1");
  assert.equal(validateBatch([jpg("size_5242880_a8_f6_s6.jpg", 5_242_880)], false).ok, true, "TC-G2-2");
  const g23 = validateBatch([jpg("size_5242881_a8_f6_s6.jpg", 5_242_881), jpg("a8_f6_s6.jpg")], false);
  assert.equal(g23.ok, false, "TC-G2-3");
  if (!g23.ok) {
    assert.equal(g23.code, "G2_TOO_LARGE");
    assert.equal(g23.file, "size_5242881_a8_f6_s6.jpg");
  }
  // the oversized file is rejected regardless of its position in the batch
  assert.equal(validateBatch([jpg("a8_f6_s6.jpg"), jpg("big.jpg", 5_242_881)], false).ok, false);
  assert.equal(MAX_FILE_BYTES, 5_242_880);

  // G2 type
  const g24 = validateBatch([{ name: "a8_f6_s6.gif", size: 1000, bytes: Uint8Array.from(GIF_HEAD) }, jpg("a8_f6_s6.jpg")], false);
  assert.equal(g24.ok, false, "TC-G2-4");
  if (!g24.ok) assert.equal(g24.code, "G2_BAD_TYPE");
  const g25 = validateBatch([{ name: "fake_a8_f6_s6.jpg", size: 19, bytes: Uint8Array.from(TXT_HEAD) }], false);
  assert.equal(g25.ok, false, "TC-G2-5");
  if (!g25.ok) assert.equal(g25.code, "G2_BAD_TYPE");
  assert.equal(validateBatch([png("a9_f7_s5.png")], false).ok, true, "TC-MOCK-3 png");
  assert.equal(validateBatch([jpg("A8_F6_S6.JPEG")], false).ok, true, "upper-case .JPEG");
  // GIF content renamed .jpg, and JPG content renamed .gif: both rejected
  assert.equal(validateBatch([{ name: "x.jpg", size: 10, bytes: Uint8Array.from(GIF_HEAD) }], false).ok, false);
  assert.equal(validateBatch([{ name: "x.gif", size: 10, bytes: Uint8Array.from(JPG_HEAD) }], false).ok, false);
  assert.equal(validateBatch([{ name: "empty.jpg", size: 0, bytes: new Uint8Array(0) }], false).ok, false);
  // works with a Node Buffer too
  assert.equal(validateBatch([{ name: "b.jpg", size: 8, bytes: Buffer.from(JPG_HEAD) }], false).ok, true);

  // G3
  const u4 = validateBatch(many(4, "u"), true);
  assert.equal(u4.ok, true, "TC-G3-1");
  assert.equal(validateBatch(many(5, "u"), true).ok, true, "TC-G3-2");
  const g33 = validateBatch(many(6, "u"), true);
  assert.equal(g33.ok, false, "TC-G3-3");
  if (!g33.ok) {
    assert.equal(g33.code, "G3_URGENT_TOO_MANY");
    assert.equal(g33.httpStatus, 400);
  }
  assert.equal(validateBatch(many(6), false).ok, true, "6 normal is fine");
  assert.equal(validateBatch([], true).ok, false, "urgent but empty");
}

for (const mode of [undefined, "0", "1"] as const) {
  test(`§2 validateBatch: G1 · G2 · G3 boundaries (BUG_MODE=${mode ?? "unset"}, no bug here)`, () => {
    withBugMode(mode, section2);
  });
}

// ---------------------------------------------------------------- G6 (TEST-DATA §5)
test("G6 checkCapacity BUG_MODE=0: 199/200 accept · 201 -> 429 · urgent never limited", () => {
  withBugMode("0", () => {
    assert.deepEqual(checkCapacity(180, 19, false), { ok: true }); // TC-G6-1 (P + n = 199)
    assert.deepEqual(checkCapacity(199, 1, false), { ok: true }); // TC-G6-2 (P + n = 200)
    const r201 = checkCapacity(200, 1, false); // TC-G6-3
    assert.equal(r201.ok, false);
    if (!r201.ok) {
      assert.equal(r201.httpStatus, 429);
      assert.equal(r201.retryAfter, 60);
    }
    assert.deepEqual(checkCapacity(200, 5, true), { ok: true }); // TC-G6-4
    const r209 = checkCapacity(192, 17, false); // TC-G6-5
    assert.equal(r209.ok, false);
    if (!r209.ok) assert.equal(r209.retryAfter, 120);
  });
});

test("G6 checkCapacity BUG_MODE=1: only P + n = 200 is wrong", () => {
  withBugMode("1", () => {
    assert.deepEqual(checkCapacity(180, 19, false), { ok: true }); // 199 still accepted
    const r200 = checkCapacity(199, 1, false); // BUG-3
    assert.equal(r200.ok, false);
    if (!r200.ok) {
      assert.equal(r200.httpStatus, 429);
      assert.equal(r200.retryAfter, 60);
    }
    const r201 = checkCapacity(200, 1, false);
    assert.equal(r201.ok, false); // 201 still 429
    if (!r201.ok) assert.equal(r201.retryAfter, 60);
    assert.deepEqual(checkCapacity(200, 5, true), { ok: true });
  });
});

test("G6 Retry-After = max(60, ceil((P + n - 200) / 8) * 60)", () => {
  assert.equal(retryAfterSeconds(200, 1), 60); // 201
  assert.equal(retryAfterSeconds(200, 8), 60); // 208
  assert.equal(retryAfterSeconds(200, 9), 120); // 209
  assert.equal(retryAfterSeconds(200, 16), 120); // 216
  assert.equal(retryAfterSeconds(200, 17), 180); // 217
  assert.equal(retryAfterSeconds(199, 1), 60); // 200 (only reachable under BUG-3)
});

// ---------------------------------------------------------------- G4 · G5
test("G4 pickGroup reproduces TC-G4-1 … TC-G4-4", () => {
  const run = (normal: number, urgent: number): string => {
    let n = normal;
    let u = urgent;
    let streak = 0;
    let out = "";
    for (;;) {
      const p = pickGroup(u > 0, n > 0, streak);
      if (p.group === null) break;
      streak = p.urgentStreak;
      if (p.group === "urgent") {
        u -= 1;
        out += "U";
      } else {
        n -= 1;
        out += "N";
      }
    }
    return out;
  };
  assert.equal(run(10, 10), "UUUUNUUUUNUUNNNNNNNN"); // TC-G4-1
  assert.equal(run(0, 10), "UUUUUUUUUU"); // TC-G4-2
  assert.equal(run(3, 3), "UUUNNN"); // TC-G4-3
  assert.equal(run(2, 10), "UUUUNUUUUNUU"); // TC-G4-4
});

test("G5 afterFailure: at most 3 attempts", () => {
  assert.equal(afterFailure(1), "retry");
  assert.equal(afterFailure(2), "retry");
  assert.equal(afterFailure(3), "error");
});

// ---------------------------------------------------------------- G8 (TEST-DATA §6)
test("G8 reason length counts code points after trim; reviewer only", () => {
  assert.equal(reasonLength("นับผิดไปบ"), 9);
  assert.equal(reasonLength("นับผิดไปบ้"), 10);
  assert.equal(reasonLength("นับผิดไปบ้า"), 11);
  assert.equal(reasonLength("   นับผิด   "), 6);

  const base = { role: "reviewer" as const, oldStatus: "OK", newStatus: "WARN" };
  assert.equal(validateOverride({ ...base, reason: "นับผิดไปบ" }).ok, false); // TC-G8-1
  assert.equal(validateOverride({ ...base, reason: "นับผิดไปบ้" }).ok, true); // TC-G8-2
  assert.equal(validateOverride({ ...base, reason: "นับผิดไปบ้า" }).ok, true); // TC-G8-3
  assert.equal(validateOverride({ ...base, reason: "   นับผิด   " }).ok, false); // TC-G8-4

  const staff = validateOverride({ ...base, role: "staff", reason: "นับผิดไปบ้า" }); // TC-G8-5
  assert.equal(staff.ok, false);
  if (!staff.ok) assert.equal(staff.httpStatus, 403);
  const admin = validateOverride({ ...base, role: "admin", reason: "นับผิดไปบ้า" }); // TC-G8-6
  assert.equal(admin.ok, false);
  if (!admin.ok) assert.equal(admin.httpStatus, 403);

  assert.equal(validateOverride({ ...base, oldStatus: "ERROR", reason: "นับผิดไปบ้า" }).ok, false);
  assert.equal(validateOverride({ ...base, newStatus: "ERROR", reason: "นับผิดไปบ้า" }).ok, false);
  assert.equal(validateOverride({ ...base, newStatus: "OK", reason: "นับผิดไปบ้า" }).ok, false);
  const okTrim = validateOverride({ ...base, oldStatus: "INVALID", newStatus: "ALERT", reason: "  นับผิดไปบ้า  " });
  assert.deepEqual(okTrim, { ok: true, reason: "นับผิดไปบ้า" });
});

// ---------------------------------------------------------------- G9 · G10 · G11 (TEST-DATA §7)
test("G9 okRate rounds half up with integers · G10 red below 60.0", () => {
  const r = (ok: number, warn: number, alert = 0) => [okRate({ ok, warn, alert }), okRateAlert({ ok, warn, alert })];
  assert.deepEqual(r(3, 2), ["60.0", "none"]); // TC-G9-1
  assert.deepEqual(r(82, 55), ["59.9", "red"]); // TC-G9-2
  assert.deepEqual(r(83, 55), ["60.1", "none"]); // TC-G9-3
  assert.deepEqual(r(1, 15), ["6.3", "red"]); // TC-G9-4 (6.25 -> 6.3)
  assert.deepEqual(r(0, 0), ["NA", "none"]); // TC-G9-5 / TC-G9-8
  assert.deepEqual(r(2, 3), ["40.0", "red"]); // TC-G9-7
  assert.deepEqual(r(2, 1), ["66.7", "none"]); // 2/3
  assert.deepEqual(r(1, 0, 0), ["100.0", "none"]);
  assert.deepEqual(r(0, 1, 1), ["0.0", "red"]);
  assert.deepEqual(r(1, 7), ["12.5", "red"]); // exact .5 stays
  assert.deepEqual(r(1, 1999), ["0.1", "red"]); // 0.05 -> 0.1 (half up)
  assert.equal(okRateTenths({ ok: 1, warn: 15, alert: 0 }), 63);

  // exhaustive check against exact rational rounding for small counts
  for (let ok = 0; ok <= 60; ok++) {
    for (let den = Math.max(ok, 1); den <= 160; den++) {
      // exact: floor(1000*ok/den + 1/2) = floor((2000*ok + den) / (2*den)), integers only
      const want = Math.floor((2000 * ok + den) / (2 * den));
      const got = okRateTenths({ ok, warn: den - ok, alert: 0 });
      assert.equal(got, want);
      // cross-check against a BigInt computation of half-up rounding
      const num = 1000n * BigInt(ok);
      const d = BigInt(den);
      const q = num / d;
      const rem = num % d;
      const half = 2n * rem >= d ? 1n : 0n;
      assert.equal(BigInt(got as number), q + half, `${ok}/${den}`);
    }
  }
});

test("G9 report row: INVALID and ERROR are not in the rate but are in the total · G11 CSV", () => {
  const counts = tally(["OK", "OK", "OK", "WARN", "WARN", "INVALID", "INVALID", "INVALID", "INVALID", "ERROR", null, "QUEUED"]);
  assert.deepEqual(counts, { ok: 3, warn: 2, alert: 0, invalid: 4, error: 1 });
  const row = reportRow("2026-12-18", "U1", counts); // TC-G9-6
  assert.equal(row.total, 10);
  assert.equal(row.okRate, "60.0");
  assert.equal(row.alertColor, "none");
  const g95 = reportRow("2026-12-18", "U1", { ok: 0, warn: 0, alert: 0, invalid: 2, error: 1 }); // TC-G9-5
  assert.equal(g95.total, 3);
  assert.equal(g95.okRate, "NA");
  assert.equal(g95.alertColor, "none");

  assert.equal(CSV_HEADER, "date,unit,total,ok,warn,alert,invalid,error,ok_rate");
  assert.equal(
    toCsv([row, reportRow("2026-12-18", "U2", tally([]))]), // TC-G11-1
    "date,unit,total,ok,warn,alert,invalid,error,ok_rate\n2026-12-18,U1,10,3,2,0,4,1,60.0\n2026-12-18,U2,0,0,0,0,0,0,NA\n",
  );
});

test("G9 dayOf uses Asia/Bangkok (UTC+7)", () => {
  assert.equal(dayOf("2026-12-19T16:59:59Z"), "2026-12-19");
  assert.equal(dayOf("2026-12-19T17:00:00Z"), "2026-12-20");
  assert.equal(dayOf("2026-12-19T17:00:01Z"), "2026-12-20");
  assert.equal(dayOf(new Date("2026-12-31T17:00:00Z")), "2027-01-01");
  const { start, end } = bangkokDayRangeUtc("2026-12-20");
  assert.equal(start.toISOString(), "2026-12-19T17:00:00.000Z");
  assert.equal(end.toISOString(), "2026-12-20T17:00:00.000Z");
  assert.throws(() => bangkokDayRangeUtc("2026-02-30"), TypeError);
  assert.throws(() => dayOf("nope"), TypeError);
});

// ---------------------------------------------------------------- G12 (TEST-DATA §8)
test("G12 permissions", () => {
  assert.equal(can("staff", "submit"), true);
  assert.equal(can("admin", "submit"), false); // TC-G12-2
  assert.equal(can("reviewer", "submit"), false);
  assert.equal(can("reviewer", "override"), true);
  assert.equal(can("staff", "override"), false);
  assert.equal(can("admin", "override"), false);
  assert.equal(pageAllowed("staff", "/telemetry"), false); // TC-G12-3
  assert.equal(pageAllowed("staff", "/report"), false); // TC-G12-3
  assert.equal(pageAllowed("admin", "/telemetry"), true);
  assert.equal(pageAllowed("admin", "/results"), false);
  assert.equal(pageAllowed("admin", "/submit?x=1"), false);
  assert.equal(pageAllowed("reviewer", "/report"), true);
  assert.equal(pageAllowed("reviewer", "/results"), true); // TC-G12-4
  assert.equal(pageAllowed(null, "/results"), false); // TC-G12-5
  assert.equal(pageAllowed(null, "/login"), null);
  assert.equal(canSeeUnit({ role: "staff", unit: "U2" }, "U1"), false); // TC-G12-1
  assert.equal(canSeeUnit({ role: "staff", unit: "U1" }, "U1"), true);
  assert.equal(canSeeUnit({ role: "reviewer", unit: null }, "U1"), true);
  assert.equal(canSeeUnit({ role: "reviewer", unit: null }, "U2"), true);
  assert.equal(canSeeUnit({ role: "admin", unit: null }, "U1"), false);
  assert.equal(resultsUnitScope({ role: "staff", unit: "U1" }), "U1");
  assert.equal(resultsUnitScope({ role: "reviewer", unit: null }), null);
  assert.equal(resultsUnitScope({ role: "admin", unit: null }), undefined);
  assert.equal(resultsUnitScope(null), undefined);
});
