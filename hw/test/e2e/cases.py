"""All 84 test cases of test/TEST-PLAN.md. Each function takes a Ctx (lib.py) and raises Fail on a mismatch."""
from __future__ import annotations

import calendar
import os
import re
import subprocess
import time
from collections import Counter

from pathlib import Path

from lib import APP_DIR, BASE, NGINX, TEST_KEY, Ctx, Fail, compose, expect, file_for

CASES: dict[str, tuple[str, callable]] = {}


def case(tc: str, title: str):
    def deco(fn):
        CASES[tc] = (title, fn)
        return fn
    return deco


def start(c: Ctx, user: str = "staff1", paused: bool | None = None) -> None:
    c.login(user)
    c.page.goto(f"{BASE}/results" if user != "admin1" else f"{BASE}/telemetry")
    c.reset()
    if paused is not None:
        c.pause(paused)


# ---------------------------------------------------------------- 3.1 R1-R4 · G7 · mock
STATUS = [
    ("TC-R1-1", "a3_f3_s3.jpg", "ALERT", "T 9"), ("TC-R1-2", "a4_f3_s3.jpg", "WARN", "T 10"),
    ("TC-R1-3", "a5_f3_s3.jpg", "WARN", "T 11"), ("TC-R1-4", "a7_f6_s6.jpg", "WARN", "T 19"),
    ("TC-R1-5", "a8_f6_s6.jpg", "OK", "T 20"), ("TC-R1-6", "a9_f6_s6.jpg", "OK", "T 21"),
    ("TC-R2-1", "a12_f12_s0.jpg", "ALERT", "N 0"),
    ("TC-R3-1", "a12_f12_s1.jpg", "WARN", "N 1"), ("TC-R3-2", "a12_f12_s2.jpg", "WARN", "N 2"),
    ("TC-R3-3", "a12_f12_s3.jpg", "OK", "N 3"), ("TC-R3-4", "a12_f12_s4.jpg", "OK", "N 4"),
    ("TC-R4-1", "a0_f0_s0.jpg", "INVALID", "T 0"), ("TC-R4-2", "a1_f0_s0.jpg", "ALERT", "T 1"),
    ("TC-R4-3", "a1_f1_s0.jpg", "ALERT", "T 2"), ("TC-R4-4", "a20_f18_s6.jpg", "OK", "T 44"),
    ("TC-R4-5", "a20_f19_s6.jpg", "OK", "T 45"), ("TC-R4-6", "a20_f20_s6.jpg", "INVALID", "T 46"),
    ("TC-PRI-1", "a0_f0_s0_pri.jpg", "INVALID", "R4 > R2"), ("TC-PRI-2", "a30_f15_s1.jpg", "INVALID", "R4 > R3"),
    ("TC-PRI-3", "a3_f3_s3_pri.jpg", "ALERT", "R1 ALERT"),
    ("TC-PRI-4", "a3_f3_s2.jpg", "ALERT", "R1 ALERT > R3 WARN"),
    ("TC-MOCK-1", "cooler.jpg", "OK", "default 8·8·8"), ("TC-MOCK-2", "a9_f7_s5_a.jpg", "OK", "suffix"),
    ("TC-MOCK-3", "a9_f7_s5.png", "OK", "PNG"),
]


def _status_case(name: str, expected: str):
    def run(c: Ctx) -> None:
        start(c)
        kind, msg = c.submit_ui([file_for(name)])
        expect(kind == "success", f"submit {name}: {kind} {msg}")
        rows = c.wait_results(1)
        c.highlight(f"[data-testid=result-row][data-item='{name}']")
        r = rows[0]
        c.note(f"{name} -> {r['status']} (attempts {r['attempts']}, upstream {r['upstream']})")
        expect(r["status"] == expected, f"{name}: status {r['status']}, expected {expected}")
    return run


for _tc, _name, _exp, _why in STATUS:
    case(_tc, f"{_name} ({_why}) → {_exp}")(_status_case(_name, _exp))


# ---------------------------------------------------------------- 3.2 G1 · G2 · G3
def names(prefix: str, n: int, tail: str = "a8_f6_s6.jpg") -> list[str]:
    return [f"{prefix}_{i:02d}_{tail}" for i in range(1, n + 1)]


def _accept(c: Ctx, files: list[dict], urgent: bool = False, final: bool = False, timeout: float = 60) -> list[dict]:
    kind, msg = c.submit_ui(files, urgent)
    expect(kind == "success", f"expected success, got {kind}: {msg}")
    rows = c.wait_results(len(files), timeout=timeout, final=final)
    expect(len(rows) == len(files), f"rows {len(rows)}, expected {len(files)}")
    return rows


def _reject(c: Ctx, files: list[dict], urgent: bool = False) -> None:
    kind, msg = c.submit_ui(files, urgent)
    c.note(f"{kind}: {msg}")
    expect(kind == "error", f"expected submit-error, got {kind}: {msg}")
    c.page.wait_for_timeout(800)
    c.page.goto(f"{BASE}/results")
    c.page.wait_for_timeout(1500)
    n = len(c.rows())
    expect(n == 0, f"rejected batch still created {n} rows")


@case("TC-G1-1", "ชุดปกติ 29 ไฟล์ → รับ 29 แถว")
def g1_1(c):
    start(c); _accept(c, [file_for(n) for n in names("g1", 29)])


@case("TC-G1-2", "ชุดปกติ 30 ไฟล์ → รับ · สถานะสุดท้ายครบใน 60 วินาที")
def g1_2(c):
    start(c)
    t0 = time.time()
    _accept(c, [file_for(n) for n in names("g1", 30)], final=True, timeout=60)
    c.note(f"30 final in {time.time() - t0:.1f}s")


@case("TC-G1-3", "ชุดปกติ 31 ไฟล์ → ปฏิเสธทั้งชุด")
def g1_3(c):
    start(c); _reject(c, [file_for(n) for n in names("g1", 31)])


@case("TC-G1-4", "ไม่เลือกไฟล์ → ปฏิเสธ")
def g1_4(c):
    start(c)
    p = c.page
    p.goto(f"{BASE}/submit")
    p.click("[data-testid=submit-send]")
    try:
        p.wait_for_selector("[data-testid=submit-error], [data-testid=submit-success]", timeout=8000)
    except Exception:
        pass
    p.wait_for_timeout(500)
    ok = p.locator("[data-testid=submit-success]").count()
    err = p.locator("[data-testid=submit-error]").count()
    blocked = p.eval_on_selector("[data-testid=submit-files]", "e => !e.checkValidity()")
    c.note(f"submit-error {err} · submit-success {ok} · browser validation blocks {blocked}")
    expect(not ok, "an empty batch was accepted")
    expect(err or blocked, "no submit-error and no validation message")
    p.goto(f"{BASE}/results"); p.wait_for_timeout(1000)
    expect(len(c.rows()) == 0, "rows were created")


@case("TC-G1-5", "ชุด 1 ไฟล์ → รับ")
def g1_5(c):
    start(c); _accept(c, [file_for("a8_f6_s6.jpg")])


@case("TC-G2-1", "JPG 5,242,879 ไบต์ → รับ")
def g2_1(c):
    start(c); _accept(c, [file_for("size_5242879_a8_f6_s6.jpg", 5242879)])


@case("TC-G2-2", "JPG 5,242,880 ไบต์ → รับ")
def g2_2(c):
    start(c); _accept(c, [file_for("size_5242880_a8_f6_s6.jpg", 5242880)])


@case("TC-G2-3", "JPG 5,242,881 ไบต์ + JPG ปกติ → ปฏิเสธทั้งชุด")
def g2_3(c):
    start(c); _reject(c, [file_for("size_5242881_a8_f6_s6.jpg", 5242881), file_for("a8_f6_s6.jpg")])


@case("TC-G2-4", "GIF + JPG → ปฏิเสธทั้งชุด")
def g2_4(c):
    start(c); _reject(c, [file_for("a8_f6_s6.gif"), file_for("a9_f6_s6.jpg")])


@case("TC-G2-5", "ไฟล์ข้อความนามสกุล .jpg → ปฏิเสธ")
def g2_5(c):
    start(c); _reject(c, [file_for("fake_a8_f6_s6.jpg", raw=b"this is plain text, not a JPEG\n" * 4)])


@case("TC-G3-1", "ด่วน 4 ไฟล์ → รับ · data-urgent=true")
def g3_1(c):
    start(c)
    rows = _accept(c, [file_for(n) for n in names("u", 4)], urgent=True)
    expect(all(r["urgent"] == "true" for r in rows), "not all rows urgent")


@case("TC-G3-2", "ด่วน 5 ไฟล์ → รับ · data-urgent=true")
def g3_2(c):
    start(c)
    rows = _accept(c, [file_for(n) for n in names("u", 5)], urgent=True)
    expect(all(r["urgent"] == "true" for r in rows), "not all rows urgent")


@case("TC-G3-3", "ด่วน 6 ไฟล์ → ปฏิเสธทั้งชุด")
def g3_3(c):
    start(c); _reject(c, [file_for(n) for n in names("u", 6)], urgent=True)


# ---------------------------------------------------------------- 3.3 G4
def _g4(c: Ctx, plan: list[tuple[str, int]], want: str) -> None:
    start(c, paused=True)
    k = {"N": 0, "U": 0}
    for kind, n in plan:
        batch = []
        for _ in range(n):
            k[kind] += 1
            batch.append(f"{'n' if kind == 'N' else 'u'}{k[kind]:02d}_a8_f6_s6.jpg")
        r = c.submit_api(batch, urgent=(kind == "U"))
        expect(r["status"] in (200, 201), f"submit {kind}{n}: HTTP {r['status']} {r['body']}")
        c.page.wait_for_timeout(50)
    c.pause(False)
    total = sum(n for _, n in plan)
    rows = c.wait_results(total, timeout=90)
    rows.sort(key=lambda r: int(r["seq"] or 0))
    got = "".join("U" if r["urgent"] == "true" else "N" for r in rows)
    c.note(f"seq order {got} (expected {want})")
    c.page.goto(f"{BASE}/results")
    c.page.wait_for_timeout(1500)
    expect(got == want, f"order {got}, expected {want}")
    for kind in ("u", "n"):  # BR-G4: inside a group, first received first served
        files = [r["item"] for r in rows if r["item"].startswith(kind)]
        expect(files == sorted(files), f"group {kind} not FIFO: {files}")


@case("TC-G4-1", "ปกติ 10 → ด่วน 5 → ด่วน 5 → ด่วน 4 : ปกติ 1")
def g4_1(c):
    _g4(c, [("N", 10), ("U", 5), ("U", 5)], "UUUUNUUUUNUUNNNNNNNN")


@case("TC-G4-2", "ด่วน 5 + ด่วน 5 ไม่มีปกติ → ด่วน 10 ติดกัน")
def g4_2(c):
    _g4(c, [("U", 5), ("U", 5)], "U" * 10)


@case("TC-G4-3", "ปกติ 3 → ด่วน 3 → ด่วน 3 · ปกติ 3")
def g4_3(c):
    _g4(c, [("N", 3), ("U", 3)], "UUUNNN")


@case("TC-G4-4", "ปกติ 2 → ด่วน 5 → ด่วน 5")
def g4_4(c):
    _g4(c, [("N", 2), ("U", 5), ("U", 5)], "UUUUNUUUUNUU")


# ---------------------------------------------------------------- 3.4 G5
G5_BATCH = ["a8_f6_s6_fail2.jpg", "a8_f6_s6_poison.jpg", "a9_f6_s6.jpg", "a3_f3_s3.jpg"]


def _g5(c: Ctx) -> dict:
    start(c)
    _accept(c, [file_for(n) for n in G5_BATCH])
    rows = c.wait_results(4, timeout=120)
    by = {r["item"]: r for r in rows}
    c.note(" · ".join(f"{k}={v['status']}/{v['attempts']}" for k, v in by.items()))
    return by


@case("TC-G5-1", "fail2 → OK · attempts 3")
def g5_1(c):
    by = _g5(c)
    c.highlight("[data-item='a8_f6_s6_fail2.jpg']")
    r = by["a8_f6_s6_fail2.jpg"]
    expect(r["status"] == "OK" and r["attempts"] == "3", f"fail2: {r['status']} attempts {r['attempts']}")


@case("TC-G5-2", "poison → ERROR · attempts 3")
def g5_2(c):
    by = _g5(c)
    c.highlight("[data-item='a8_f6_s6_poison.jpg']")
    r = by["a8_f6_s6_poison.jpg"]
    expect(r["status"] == "ERROR" and r["attempts"] == "3", f"poison: {r['status']} attempts {r['attempts']}")


@case("TC-G5-3", "รายการปกติในชุดเดียวกัน → OK · ALERT · attempts 1")
def g5_3(c):
    by = _g5(c)
    c.highlight("[data-item='a9_f6_s6.jpg'], [data-item='a3_f3_s3.jpg']")
    a, b = by["a9_f6_s6.jpg"], by["a3_f3_s3.jpg"]
    expect(a["status"] == "OK" and a["attempts"] == "1", f"a9_f6_s6: {a['status']}/{a['attempts']}")
    expect(b["status"] == "ALERT" and b["attempts"] == "1", f"a3_f3_s3: {b['status']}/{b['attempts']}")


@case("TC-G5-4", "ส่ง poison ซ้ำ → รายการใหม่ ERROR · รายการเดิมไม่เปลี่ยน")
def g5_4(c):
    start(c)
    _accept(c, [file_for("a8_f6_s6_poison.jpg")])
    first = c.wait_results(1, timeout=120)[0]
    kind, msg = c.submit_ui([file_for("a8_f6_s6_poison.jpg")])
    expect(kind == "success", f"resubmit: {kind} {msg}")
    rows = c.wait_results(2, timeout=120)
    old = [r for r in rows if r["id"] == first["id"]][0]
    new = [r for r in rows if r["id"] != first["id"]][0]
    c.highlight("[data-item='a8_f6_s6_poison.jpg']")
    c.note(f"old {old['status']}/{old['attempts']} · new {new['status']}/{new['attempts']}")
    expect(new["status"] == "ERROR", f"new item {new['status']}")
    expect(old["status"] == first["status"] == "ERROR" and old["attempts"] == first["attempts"], "old item changed")


# ---------------------------------------------------------------- 3.5 G6
def _fill(c: Ctx, p: int) -> None:
    i = 0
    while i < p:
        n = min(30, p - i)
        r = c.submit_api([f"p{i + j + 1:03d}_a8_f6_s6.jpg" for j in range(n)])
        expect(r["status"] in (200, 201), f"fill to {p}: HTTP {r['status']} at {i}")
        i += n


def _pending(c: Ctx) -> int:
    c.login("admin1")
    c.page.goto(f"{BASE}/telemetry")
    c.page.wait_for_selector("[data-testid=telemetry-pending]")
    c.page.wait_for_timeout(1200)
    c.highlight("[data-testid=telemetry-pending]")
    return int(c.page.get_attribute("[data-testid=telemetry-pending]", "data-value"))


def _submit_capture(c: Ctx, files, urgent=False):
    with c.page.expect_response(lambda r: "/api/batches" in r.url and r.request.method == "POST") as resp:
        kind, msg = c.submit_ui(files, urgent)
    r = resp.value
    return kind, msg, r.status, r.headers.get("retry-after")


@case("TC-G6-1", "P = 199 → รับทุกชุด · telemetry-pending 199")
def g6_1(c):
    start(c, paused=True); _fill(c, 199)
    p = _pending(c)
    c.note(f"pending {p}")
    expect(p == 199, f"telemetry-pending {p}, expected 199")


@case("TC-G6-2", "P + n = 200 → รับ · pending 200")
def g6_2(c):
    start(c, paused=True); _fill(c, 199)
    kind, msg, st, ra = _submit_capture(c, [file_for("p200_a8_f6_s6.jpg")])
    c.note(f"{kind} HTTP {st}")
    expect(kind == "success", f"P+n=200 rejected: HTTP {st} {msg}")
    p = _pending(c)
    expect(p == 200, f"telemetry-pending {p}, expected 200")


@case("TC-G6-3", "P + n = 201 → 429 · Retry-After 60")
def g6_3(c):
    start(c, paused=True); _fill(c, 200)
    kind, msg, st, ra = _submit_capture(c, [file_for("p201_a8_f6_s6.jpg")])
    c.note(f"{kind} HTTP {st} Retry-After {ra}: {msg}")
    expect(st == 429 and kind == "error", f"HTTP {st} {kind}")
    expect(ra == "60", f"Retry-After {ra}, expected 60")


@case("TC-G6-4", "ที่ P = 200 ส่งด่วน 5 → รับ")
def g6_4(c):
    start(c, paused=True); _fill(c, 200)
    kind, msg, st, ra = _submit_capture(c, [file_for(n) for n in names("u", 5)], urgent=True)
    c.note(f"{kind} HTTP {st}")
    expect(kind == "success", f"urgent batch rejected at P=200: HTTP {st} {msg}")


@case("TC-G6-5", "P = 192 ส่งปกติ 17 → 429 · Retry-After 120")
def g6_5(c):
    start(c, paused=True); _fill(c, 192)
    r = c.submit_api([f"q{j:02d}_a8_f6_s6.jpg" for j in range(17)])
    ok = r["status"] == 429 and r["retryAfter"] == "120"
    c.show_check("TC-G6-5", "P = 192 · n = 17 · P + n = 209", [
        ("POST /api/batches 17 ไฟล์ (ปกติ)", f"HTTP {r['status']}", r["status"] == 429),
        ("Retry-After = max(60, ⌈9 ÷ 8⌉ × 60) = 120", f"{r['retryAfter']}", r["retryAfter"] == "120"),
    ])
    expect(ok, f"HTTP {r['status']} Retry-After {r['retryAfter']}")


# ---------------------------------------------------------------- 3.6 G8
def _ok_item(c: Ctx, name: str = "a9_f6_s6.jpg") -> dict:
    start(c)
    _accept(c, [file_for(name)])
    return c.wait_results(1)[0]


def _override_ui(c: Ctx, item: str, status: str, reason: str) -> tuple[bool, str]:
    p = c.page
    p.goto(f"{BASE}/results")
    row = p.locator(f"[data-testid=result-row][data-item='{item}']")
    row.locator("[data-testid=override-open]").click()
    p.wait_for_selector("[data-testid=override-dialog][open]")
    p.select_option("[data-testid=override-status]", status)
    p.fill("[data-testid=override-reason]", reason)
    p.wait_for_timeout(400)
    p.click("[data-testid=override-submit]")
    p.wait_for_timeout(1500)
    if p.locator("[data-testid=override-error]").count() and p.locator("[data-testid=override-error]").is_visible():
        return False, p.inner_text("[data-testid=override-error]").strip()
    return True, ""


def _g8(c: Ctx, reason: str, accept: bool) -> None:
    it = _ok_item(c)
    c.login("reviewer1")
    ok, err = _override_ui(c, it["item"], "WARN", reason)
    c.page.goto(f"{BASE}/results"); c.page.wait_for_timeout(1200)
    r = [x for x in c.rows() if x["id"] == it["id"]][0]
    c.highlight(f"[data-testid=result-row][data-id='{it['id']}']")
    c.note(f"reason {len(reason.strip())} code points · accepted {ok} {err} · status {r['status']} original {r['original']}")
    if accept:
        expect(ok and r["status"] == "WARN" and r["original"] == "OK", f"not accepted: {err} status {r['status']} original {r['original']}")
    else:
        expect(not ok and r["status"] == "OK", f"accepted a {len(reason.strip())}-character reason (status {r['status']})")


@case("TC-G8-1", "เหตุผล 9 ตัวอักษร → ปฏิเสธ")
def g8_1(c):
    _g8(c, "นับผิดไปบ", False)


@case("TC-G8-2", "เหตุผล 10 ตัวอักษร → รับ · เก็บสถานะเดิม ผู้แก้ และเวลา")
def g8_2(c):
    _g8(c, "นับผิดไปบ้", True)
    it = c.rows()[0]
    st, body, _ = c.api("GET", f"/api/items/{it['id']}/override")
    hist = body.get("overrides") or body.get("history") or body.get("items") or [] if isinstance(body, dict) else []
    h = hist[0] if hist else {}
    who = h.get("reviewer") or h.get("by") or h.get("username")
    at = h.get("at") or ""
    age = time.time() - calendar.timegm(time.strptime(at[:19], "%Y-%m-%dT%H:%M:%S")) if at else 1e9
    c.note(f"history HTTP {st}: by {who} · at {at} · old {h.get('oldStatus')} → new {h.get('newStatus')}")
    c.show_check("TC-G8-2", "ประวัติการแก้ผล", [(f"GET /api/items/{it['id']}/override · ผู้แก้", str(who), who == "reviewer1"),
                                               ("เวลาที่แก้ (UTC)", at, 0 <= age < 300),
                                               ("สถานะเดิม → ใหม่", f"{h.get('oldStatus')} → {h.get('newStatus')}", h.get("oldStatus") == "OK" and h.get("newStatus") == "WARN")])
    expect(st == 200 and who == "reviewer1" and 0 <= age < 300, f"history: HTTP {st} {h}")


@case("TC-G8-3", "เหตุผล 11 ตัวอักษร → รับ")
def g8_3(c):
    _g8(c, "นับผิดไปบ้า", True)


@case("TC-G8-4", "เหตุผลมีช่องว่างหัวท้าย เหลือ 6 → ปฏิเสธ")
def g8_4(c):
    _g8(c, "   นับผิด   ", False)


@case("TC-G8-5", "staff1 → ไม่มีปุ่มแก้ผล · API 403")
def g8_5(c):
    it = _ok_item(c)
    n = c.page.locator("[data-testid=override-open]").count()
    st, body, _ = c.api("POST", f"/api/items/{it['id']}/override", data={"status": "WARN", "reason": "staff tries to edit"})
    c.note(f"override-open buttons {n} · API HTTP {st}")
    c.show_check("TC-G8-5", "staff1 แก้ผล", [("ปุ่ม override-open บน /results", f"{n} ปุ่ม", n == 0),
                                               (f"POST /api/items/{it['id']}/override", f"HTTP {st}", st == 403)])
    expect(n == 0 and st == 403, f"buttons {n}, HTTP {st}")


@case("TC-G8-6", "admin1 → API แก้ผล 403")
def g8_6(c):
    it = _ok_item(c)
    c.login("admin1")
    st, body, _ = c.api("POST", f"/api/items/{it['id']}/override", data={"status": "WARN", "reason": "admin tries to edit"})
    c.show_check("TC-G8-6", "admin1 แก้ผล", [(f"POST /api/items/{it['id']}/override (admin1)", f"HTTP {st}", st == 403)])
    expect(st == 403, f"HTTP {st}")


# ---------------------------------------------------------------- 3.7 G9 · G10 · G11
KIND = {"OK": "a9_f6_s6", "WARN": "a7_f6_s6", "ALERT": "a3_f3_s3", "INVALID": "a0_f0_s0", "ERROR": "a8_f6_s6_poison"}


def _seed(c: Ctx, counts: dict[str, int], user: str = "staff1") -> int:
    start(c, user)
    names_ = [f"{KIND[k]}_{k.lower()}{i:03d}.jpg" for k, n in counts.items() for i in range(n)]
    for i in range(0, len(names_), 30):
        r = c.submit_api(names_[i:i + 30])
        expect(r["status"] in (200, 201), f"seed: HTTP {r['status']}")
    c.wait_results(len(names_), timeout=240)
    return len(names_)


def _report_row(c: Ctx, unit: str = "U1") -> dict:
    c.login("reviewer1")
    c.page.goto(f"{BASE}/report")
    c.page.wait_for_selector(f"[data-testid=report-row][data-unit='{unit}']")
    c.page.wait_for_timeout(800)
    c.highlight(f"[data-testid=report-row][data-unit='{unit}']")
    return c.page.eval_on_selector(f"[data-testid=report-row][data-unit='{unit}']",
                                   "e => ({rate: e.dataset.okRate, alert: e.dataset.alert, total: e.dataset.total, date: e.dataset.date})")


def _g9(c: Ctx, counts: dict[str, int], rate: str, alert: str, total: int | None = None) -> None:
    _seed(c, counts)
    r = _report_row(c)
    c.note(f"U1 ok_rate {r['rate']} · alert {r['alert']} · total {r['total']}")
    expect(r["rate"] == rate, f"ok_rate {r['rate']}, expected {rate}")
    expect(r["alert"] == alert, f"data-alert {r['alert']}, expected {alert}")
    if total is not None:
        expect(r["total"] == str(total), f"data-total {r['total']}, expected {total}")


@case("TC-G9-1", "OK 3 · WARN 2 → 60.0 · ไม่แดง")
def g9_1(c):
    _g9(c, {"OK": 3, "WARN": 2}, "60.0", "none")


@case("TC-G9-2", "OK 82 · WARN 55 → 59.9 · แดง")
def g9_2(c):
    _g9(c, {"OK": 82, "WARN": 55}, "59.9", "red")


@case("TC-G9-3", "OK 83 · WARN 55 → 60.1 · ไม่แดง")
def g9_3(c):
    _g9(c, {"OK": 83, "WARN": 55}, "60.1", "none")


@case("TC-G9-4", "OK 1 · WARN 15 → 6.3 (ปัดครึ่งขึ้น) · แดง")
def g9_4(c):
    _g9(c, {"OK": 1, "WARN": 15}, "6.3", "red")


@case("TC-G9-5", "INVALID 2 · ERROR 1 → NA · total 3")
def g9_5(c):
    _g9(c, {"INVALID": 2, "ERROR": 1}, "NA", "none", 3)


@case("TC-G9-6", "OK 3 · WARN 2 · INVALID 4 · ERROR 1 → 60.0 · total 10")
def g9_6(c):
    _g9(c, {"OK": 3, "WARN": 2, "INVALID": 4, "ERROR": 1}, "60.0", "none", 10)


@case("TC-G9-7", "แก้ OK 1 รายการเป็น WARN → 40.0 · แดง")
def g9_7(c):
    _seed(c, {"OK": 3, "WARN": 2})
    c.login("reviewer1")
    ok, err = _override_ui(c, "a9_f6_s6_ok000.jpg", "WARN", "นับผิด สต็อกจริงน้อยกว่า")
    expect(ok, f"override failed: {err}")
    r = _report_row(c)
    c.note(f"after override U1 ok_rate {r['rate']} · alert {r['alert']}")
    expect(r["rate"] == "40.0" and r["alert"] == "red", f"ok_rate {r['rate']} alert {r['alert']}")


@case("TC-G9-8", "U2 ไม่ส่ง → total 0 · NA")
def g9_8(c):
    start(c, "reviewer1")
    r = _report_row(c, "U2")
    c.note(f"U2 {r}")
    expect(r["total"] == "0" and r["rate"] == "NA" and r["alert"] == "none", f"U2 {r}")


@case("TC-G11-1", "ดาวน์โหลด CSV → หัวคอลัมน์และแถว U1 ตรงกับรายงาน")
def g11_1(c):
    _seed(c, {"OK": 3, "WARN": 2, "INVALID": 4, "ERROR": 1})
    r = _report_row(c)
    with c.page.expect_download() as dl:
        c.page.click("[data-testid=report-export-csv]")
    text = open(dl.value.path(), encoding="utf-8-sig").read()
    lines = [x.strip() for x in text.strip().splitlines()]
    want_row = f"{r['date']},U1,10,3,2,0,4,1,60.0"
    c.note(f"csv header {lines[0]} · U1 row {[x for x in lines if ',U1,' in x]}")
    c.show_check("TC-G11-1", f"report-{r['date']}.csv", [
        ("บรรทัดหัว", lines[0], lines[0] == "date,unit,total,ok,warn,alert,invalid,error,ok_rate"),
        (f"แถว U1 = {want_row}", next((x for x in lines if ",U1," in x), "(ไม่มี)"), want_row in lines)])
    expect(lines[0] == "date,unit,total,ok,warn,alert,invalid,error,ok_rate", f"header {lines[0]}")
    expect(want_row in lines, f"U1 row missing: {lines}")


# ---------------------------------------------------------------- 3.8 G12 · login
def _blocked(c: Ctx, path: str) -> tuple[bool, str]:
    resp = c.page.goto(f"{BASE}{path}")
    c.page.wait_for_timeout(800)
    url = c.page.url
    st = resp.status if resp else 0
    blocked = st == 403 or not url.rstrip("/").endswith(path)
    return blocked, f"{path} → HTTP {st} · url {url.replace(BASE, '')}"


@case("TC-G12-1", "staff2 ไม่เห็นผลของ U1")
def g12_1(c):
    start(c)
    _accept(c, [file_for("a9_f6_s6_u1.jpg")])
    c.wait_results(1)
    c.login("staff2")
    c.page.goto(f"{BASE}/results"); c.page.wait_for_timeout(1500)
    u1 = [r for r in c.rows() if r["unit"] == "U1"]
    c.note(f"staff2 sees {len(c.rows())} rows, U1 rows {len(u1)}")
    expect(not u1, f"staff2 sees {len(u1)} U1 rows")


@case("TC-G12-2", "admin1 เปิด /submit และเรียก API ส่งชุด → ถูกกัน")
def g12_2(c):
    start(c, "admin1")
    blocked, info = _blocked(c, "/submit")
    r = c.submit_api(["a8_f6_s6.jpg"])
    c.show_check("TC-G12-2", "admin1 ส่งงาน", [("เปิด /submit", info, blocked),
                                               ("POST /api/batches (admin1)", f"HTTP {r['status']}", r["status"] in (401, 403))])
    expect(blocked and r["status"] in (401, 403), f"{info} · API {r['status']}")


@case("TC-G12-3", "staff1 เปิด /telemetry และ /report → ถูกกัน")
def g12_3(c):
    start(c)
    b1, i1 = _blocked(c, "/telemetry")
    b2, i2 = _blocked(c, "/report")
    c.show_check("TC-G12-3", "staff1 เปิดหน้าที่ไม่มีสิทธิ์", [("เปิด /telemetry", i1, b1), ("เปิด /report", i2, b2)])
    expect(b1 and b2, f"{i1} · {i2}")


@case("TC-G12-4", "reviewer1 เห็นทั้ง U1 และ U2")
def g12_4(c):
    start(c)
    _accept(c, [file_for("a9_f6_s6_u1.jpg")])
    c.login("staff2")
    _accept(c, [file_for("a9_f6_s6_u2.jpg")])
    c.login("reviewer1")
    rows = c.wait_results(2)
    units = sorted({r["unit"] for r in rows})
    c.note(f"reviewer1 units {units}")
    expect(units == ["U1", "U2"], f"units {units}")


@case("TC-G12-5", "ไม่ล็อกอิน เปิด /results → /login")
def g12_5(c):
    c.page.goto(f"{BASE}/results")
    c.page.wait_for_timeout(1500)
    c.note(f"url {c.page.url}")
    expect("/login" in c.page.url, f"url {c.page.url}")


HOME = {"staff1": "/submit", "staff2": "/submit", "reviewer1": "/results", "admin1": "/telemetry"}


@case("TC-AUTH-1", "ล็อกอิน 4 บัญชี → หน้าแรกตามบทบาท · ออกจากระบบได้")
def auth_1(c):
    seen = []
    for u, home in HOME.items():
        c.login(u, via_ui=True)
        c.page.wait_for_selector("[data-testid=current-user]")
        who = c.page.inner_text("[data-testid=current-user]")
        path = c.page.url.replace(BASE, "")
        seen.append(f"{u} → {path} ({who})")
        expect(path.startswith(home) and u in who, f"{u}: landed {path}, current-user {who}")
        c.page.click("[data-testid=logout]")
        c.page.wait_for_url("**/login**", timeout=10000)
        c.user = None
    c.note(" · ".join(seen))


@case("TC-AUTH-2", "รหัสผ่านผิด → login-error")
def auth_2(c):
    c.page.goto(f"{BASE}/login")
    c.page.fill("[data-testid=login-username]", "staff1")
    c.page.fill("[data-testid=login-password]", "wrong-password")
    c.page.click("[data-testid=login-submit]")
    c.page.wait_for_selector("[data-testid=login-error]", timeout=10000)
    c.page.wait_for_timeout(800)
    has = [k["name"] for k in c.context.cookies() if k["name"] == "cc_session"]
    st, me, _ = c.api("GET", "/api/auth/me")
    user = me.get("user") if isinstance(me, dict) else "?"
    c.note(f"url {c.page.url} · {c.page.inner_text('[data-testid=login-error]')} · session cookie {bool(has)} · /api/auth/me {st} user={user}")
    expect("/login" in c.page.url, "left /login")
    expect(not has and st == 200 and user is None, f"session after a bad login: cookie {bool(has)}, /api/auth/me {st} user={user}")


# ---------------------------------------------------------------- 3.9 system
def _upstreams(c: Ctx) -> list[dict]:
    c.login("admin1")
    c.page.goto(f"{BASE}/telemetry")
    c.page.wait_for_timeout(2500)
    c.highlight("[data-testid=upstream-row]")
    return c.page.eval_on_selector_all("[data-testid=upstream-row]",
                                       "els => els.map(e => ({up: e.dataset.upstream, state: e.dataset.state, count: +e.dataset.count}))")


@case("TC-UP-1", "30 ไฟล์ → ทั้ง 2 upstream รับงาน")
def up_1(c):
    start(c)
    _accept(c, [file_for(n) for n in names("up", 30)], final=True)
    ups = _upstreams(c)
    log = (APP_DIR / "logs" / "nginx_access.log").read_text(encoding="utf-8", errors="replace").splitlines()[-200:]
    addrs = {ln.split("|")[2] for ln in log if ln.count("|") >= 3 and "/v1/predict" in ln}
    c.note(f"upstream rows {ups} · nginx upstream addrs (last 200 lines) {sorted(addrs)}")
    expect(len(ups) == 2 and all(u["count"] > 0 for u in ups), f"upstream rows {ups}")
    expect(len(addrs) >= 2, f"nginx log upstreams {addrs}")
    expect(sum(u["count"] for u in ups) == 30, f"upstream requests {sum(u['count'] for u in ups)} for 30 images")


@case("TC-UP-2", "หยุด mock-ai-1 → งานไม่ ERROR · mock-ai-1 down")
def up_2(c):
    start(c)
    stop = compose("stop", "mock-ai-1")
    try:
        expect(stop.returncode == 0, f"compose stop: {stop.stderr[-200:]}")
        c.page.wait_for_timeout(10000)
        _accept(c, [file_for(n) for n in names("fo", 20)], final=True, timeout=180)
        rows = c.rows()
        bad = [r for r in rows if r["status"] == "ERROR"]
        ups = _upstreams(c)
        c.note(f"ERROR {len(bad)} / {len(rows)} · upstreams {ups}")
        expect(not bad, f"{len(bad)} ERROR items")
        expect(any(u["state"] == "down" for u in ups), f"no upstream down: {ups}")
    finally:
        compose("start", "mock-ai-1")


@case("TC-KEY-1", "NGINX ไม่มี Authorization → 401")
def key_1(c):
    r = c.context.request.post(f"{NGINX}/v1/predict", multipart={"file": {"name": "a8_f6_s6.jpg", "mimeType": "image/jpeg",
                                                                          "buffer": file_for("a8_f6_s6.jpg")["buffer"]}})
    c.show_check("TC-KEY-1", "NGINX API key", [("POST :8080/v1/predict ไม่มี Authorization", f"HTTP {r.status}", r.status == 401)])
    expect(r.status == 401, f"HTTP {r.status}")


@case("TC-STAMP-1", "build-stamp ครบทุกหน้า")
def stamp_1(c):
    pages = {"staff1": ["/submit", "/results"], "reviewer1": ["/results", "/report"], "admin1": ["/telemetry"]}
    seen = []
    for u, paths in pages.items():
        c.login(u)
        for p in paths:
            c.page.goto(f"{BASE}{p}")
            c.page.wait_for_selector("[data-testid=build-stamp]")
            c.highlight("[data-testid=build-stamp]")
            s = c.page.inner_text("[data-testid=build-stamp]")
            commit = c.page.get_attribute("[data-testid=build-stamp]", "data-commit") or ""
            ok = ("hw-1a-cy85i0" in s and "AI_MODE=mock" in s and "UTC" in s
                  and re.fullmatch(r"[0-9a-f]{7}", commit) is not None and f"commit {commit}" in s)
            seen.append(f"{u}{p}: {s}")
            expect(ok, f"{p}: build-stamp '{s}'")
    c.note(" | ".join(seen))


@case("TC-TEL-1", "พัก Dispatcher มีงานปกติ 7 → telemetry-pending 7")
def tel_1(c):
    start(c, paused=True)
    r = c.submit_api([f"t{j}_a8_f6_s6.jpg" for j in range(7)])
    expect(r["status"] in (200, 201), f"submit HTTP {r['status']}")
    p = _pending(c)
    paused = c.page.get_attribute("[data-testid=telemetry-detail]", "data-paused")
    c.note(f"pending {p} · paused {paused}")
    expect(p == 7, f"telemetry-pending {p}")


@case("TC-API-1", "API ทดสอบไม่มี key หรือ key ผิด → ปฏิเสธ · ข้อมูลไม่ถูกลบ")
def api_1(c):
    start(c)
    _accept(c, [file_for("a8_f6_s6.jpg")])
    s1, _, _ = c.api("POST", "/api/test/reset")
    s2, _, _ = c.api("POST", "/api/test/reset", headers={"X-Test-Key": "wrong-key"})
    s3, _, _ = c.api("POST", "/api/test/dispatcher", data={"paused": True})
    s4, _, _ = c.api("POST", "/api/test/dispatcher", data={"paused": True}, headers={"X-Test-Key": "wrong-key"})
    _, d, _ = c.api("GET", "/api/test/dispatcher", headers={"X-Test-Key": TEST_KEY})
    c.page.goto(f"{BASE}/results"); c.page.wait_for_timeout(1000)
    n = len(c.rows())
    c.show_check("TC-API-1", "POST /api/test/reset", [("ไม่มี X-Test-Key", f"HTTP {s1}", s1 in (401, 403)),
                                                      ("X-Test-Key ผิด", f"HTTP {s2}", s2 in (401, 403)),
                                                      ("รายการยังอยู่", f"{n} แถว", n == 1),
                                                      ("POST /api/test/dispatcher ไม่มี key", f"HTTP {s3}", s3 in (401, 403)),
                                                      ("POST /api/test/dispatcher key ผิด", f"HTTP {s4}", s4 in (401, 403)),
                                                      ("Dispatcher ยังไม่ถูกพัก", f"paused={d.get('paused')}", d.get("paused") is False)])
    expect(s1 in (401, 403) and s2 in (401, 403) and n == 1 and s3 in (401, 403) and s4 in (401, 403) and d.get("paused") is False,
           f"reset {s1}/{s2} · rows {n} · dispatcher {s3}/{s4} paused={d.get('paused')}")


@case("TC-HEALTH-1", "GET /api/health → 200")
def health_1(c):
    t0 = time.time()
    st, body, _ = c.api("GET", "/api/health")
    c.show_check("TC-HEALTH-1", "/api/health", [("GET /api/health", f"HTTP {st} · {time.time() - t0:.2f}s", st == 200),
                                                 ('body = {"status":"ok"}', str(body)[:120], body == {"status": "ok"})])
    expect(st == 200 and body == {"status": "ok"}, f"HTTP {st} {body}")


@case("TC-RES-1", "results-summary และข้อมูลทุกแถว")
def res_1(c):
    start(c)
    files = ["a9_f6_s6.jpg", "a8_f6_s6.jpg", "a7_f6_s6.jpg", "a3_f3_s3.jpg"]
    _accept(c, [file_for(n) for n in files])
    rows = c.wait_results(4)
    c.page.reload(); c.page.wait_for_timeout(1500)
    c.highlight("[data-testid=results-summary]")
    cnt = c.page.get_attribute("[data-testid=results-summary]", "data-count")
    pend = c.page.get_attribute("[data-testid=results-summary]", "data-pending")
    st = Counter(r["status"] for r in rows)
    c.note(f"summary count {cnt} pending {pend} · statuses {dict(st)}")
    expect(cnt == "4" and pend == "0", f"summary {cnt}/{pend}")
    expect(st == Counter({"OK": 2, "WARN": 1, "ALERT": 1}), f"statuses {dict(st)}")
    expect(all(r["requestId"] for r in rows), "row without request_id")


# ---------------------------------------------------------------- added after the cross-review (PLAN-REVIEW.md)
def _run(args: list[str], cwd: Path, env: dict | None = None, text: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=text)


@case("TC-G1-6", "ชุดปกติ 2 ไฟล์ → รับ 2 แถว (R-01)")
def g1_6(c):
    start(c); _accept(c, [file_for("a8_f6_s6.jpg"), file_for("a9_f6_s6.jpg")])


def _mock_delay(ms: int) -> None:
    r = _run(["docker", "compose", "up", "-d", "mock-ai-0", "mock-ai-1"], APP_DIR, dict(os.environ, MOCK_DELAY_MS=str(ms)))
    if r.returncode:
        raise Fail(f"compose up MOCK_DELAY_MS={ms}: {r.stderr[-200:]}")
    time.sleep(6)


def _g5_time(c: Ctx, seconds: int, want: str, attempts: str, timeout: float) -> None:
    start(c)
    _mock_delay(seconds * 1000)
    try:
        t0 = time.time()
        _accept(c, [file_for(f"t{seconds}_a9_f6_s6.jpg")])
        r = c.wait_results(1, timeout=timeout)[0]
        c.highlight("[data-testid=result-row]")
        c.note(f"mock delay {seconds}s → {r['status']} attempts {r['attempts']} after {time.time() - t0:.0f}s")
        expect(r["status"] == want and r["attempts"] == attempts, f"{seconds}s: {r['status']} attempts {r['attempts']}")
    finally:
        _mock_delay(200)


@case("TC-G5-5", "ตอบใน 59 วินาที → สำเร็จครั้งแรก (R-03)")
def g5_5(c):
    _g5_time(c, 59, "OK", "1", 120)


@case("TC-G5-6", "ตอบใน 60 วินาที → สำเร็จครั้งแรก (R-03)")
def g5_6(c):
    _g5_time(c, 60, "OK", "1", 120)


@case("TC-G5-7", "ตอบใน 61 วินาที → timeout ทุกครั้ง → ERROR · attempts 3 (R-03)")
def g5_7(c):
    _g5_time(c, 61, "ERROR", "3", 260)


@case("TC-G6-6", "P = 192 ส่งปกติ 16 (P + n = 208) → 429 · Retry-After 60 (R-04)")
def g6_6(c):
    start(c, paused=True); _fill(c, 192)
    r = c.submit_api([f"q{j:02d}_a8_f6_s6.jpg" for j in range(16)])
    c.show_check("TC-G6-6", "P = 192 · n = 16 · P + n = 208", [
        ("POST /api/batches 16 ไฟล์ (ปกติ)", f"HTTP {r['status']}", r["status"] == 429),
        ("Retry-After = max(60, ⌈8 ÷ 8⌉ × 60) = 60", f"{r['retryAfter']}", r["retryAfter"] == "60")])
    expect(r["status"] == 429 and r["retryAfter"] == "60", f"HTTP {r['status']} Retry-After {r['retryAfter']}")


@case("TC-G9-9", "OK 3 · WARN 1 · ALERT 1 → 60.0 (ตัวหารรวม ALERT) (R-08)")
def g9_9(c):
    _g9(c, {"OK": 3, "WARN": 1, "ALERT": 1}, "60.0", "none", 5)


@case("TC-G12-6", "admin1 เปิด /results และ /report → ถูกกัน (R-10)")
def g12_6(c):
    start(c, "admin1")
    b1, i1 = _blocked(c, "/results")
    b2, i2 = _blocked(c, "/report")
    s1, _, _ = c.api("GET", "/api/results")
    s2, _, _ = c.api("GET", "/api/report")
    c.show_check("TC-G12-6", "admin1 เปิดหน้าของผู้ส่งงานและผู้ตรวจทาน", [
        ("เปิด /results", i1, b1), ("เปิด /report", i2, b2),
        ("GET /api/results", f"HTTP {s1}", s1 in (401, 403)), ("GET /api/report", f"HTTP {s2}", s2 in (401, 403))])
    expect(b1 and b2 and s1 in (401, 403) and s2 in (401, 403), f"{i1} · {i2} · api {s1}/{s2}")


@case("TC-RES-2", "300 รายการแสดงครบในหน้าเดียว (R-12)")
def res_2(c):
    start(c)
    for b in range(10):
        r = c.submit_api([f"r{b:02d}{j:02d}_a9_f6_s6.jpg" for j in range(30)])
        expect(r["status"] in (200, 201), f"batch {b}: HTTP {r['status']}")
        c.wait_results(30 * (b + 1), timeout=60)  # stay under the G6 cap of 200 queued normal items
    c.wait_results(300, timeout=60)
    c.page.goto(f"{BASE}/results"); c.page.wait_for_timeout(2500)
    n = len(c.rows())
    pager = c.page.locator("text=/หน้าถัดไป|next page/i").count()
    c.page.evaluate("window.scrollTo(0, document.body.scrollHeight)"); c.page.wait_for_timeout(1500)
    c.note(f"rows on one page {n} · pager links {pager}")
    expect(n >= 300 and pager == 0, f"rows {n}, pager {pager}")


def _secret_values() -> dict[str, str]:
    """Secret values that must never be in git: read locally, never printed."""
    out = {}
    files = [Path(r"D:/AI Coding/cwn-id1-kit/track-a/ai_api_key.env"),
             Path(r"D:/AI Coding/Teaching_CWN2026/03_week03/01_VastAi_Skill/.env")]
    for f in files:
        if not f.exists():
            continue
        for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                v = v.strip().strip('"').strip("'")
                if len(v) >= 16:
                    out[k.strip()] = v
    return out


@case("TC-SEC-1", "ไม่มี API key / token ใน git ทุก branch ทุก commit (R-18 · NFR-06)")
def sec_1(c):
    repo = APP_DIR.parents[1]
    _run(["git", "fetch", "-q", "origin"], repo)
    refs = _run(["git", "for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes"], repo).stdout.split()
    log = _run(["git", "log", "--all", "-p", "--no-color", "--no-ext-diff", "--text"], repo, text=False).stdout
    secrets = _secret_values()
    hits = {k: log.count(v.encode()) for k, v in secrets.items()}
    commits = _run(["git", "rev-list", "--all", "--count"], repo).stdout.strip()
    lines = [(f"ค้น {len(secrets)} ค่า ({', '.join(sorted(secrets))}) ใน {commits} commit · {len(refs)} ref",
              ", ".join(refs)[:160], bool(secrets))]
    lines += [(k, f"พบ {n} ครั้ง", n == 0) for k, n in sorted(hits.items())]
    c.show_check("TC-SEC-1", "git log --all -p (ไม่แสดงค่า key)", lines)
    c.note(f"{len(secrets)} secrets · {commits} commits · refs {refs} · hits {hits}")
    expect(bool(secrets) and all(n == 0 for n in hits.values()), f"hits {hits}")


# ---------------------------------------------------------------- added after exploration findings F1 · F4 (EXPLORATION.md)
@case("TC-DUP-1", "กดส่งงาน 3 ครั้งติดกัน → ได้ 1 ชุด (F1)")
def dup_1(c):
    start(c)
    p = c.page
    p.goto(f"{BASE}/submit")
    p.set_input_files("[data-testid=submit-files]", [file_for("a8_f6_s6.jpg"), file_for("a9_f6_s6.jpg")])
    p.evaluate("() => { const b = document.querySelector('[data-testid=submit-send]'); b.click(); b.click(); b.click(); }")
    p.wait_for_selector("[data-testid=submit-success], [data-testid=submit-error]", timeout=30000)
    p.wait_for_timeout(2500)
    st, body, _ = c.api("GET", "/api/batches")
    n = len(body.get("batches", [])) if isinstance(body, dict) else -1
    c.highlight("[data-testid=batch-row]")
    rows = c.wait_results(2)
    c.note(f"batches {n} · rows {len(rows)}")
    expect(n == 1 and len(rows) == 2, f"batches {n}, rows {len(rows)} after 3 quick clicks")


@case("TC-UP-3", "upstream ล่มทั้งหมดแล้วกลับมา → /telemetry มี 2 แถว ไม่มีแถวชื่อกลุ่ม (F4)")
def up_3(c):
    start(c)
    stop = compose("stop", "mock-ai-0", "mock-ai-1")
    try:
        expect(stop.returncode == 0, f"compose stop: {stop.stderr[-200:]}")
        _accept(c, [file_for("down_a9_f6_s6.jpg")])
        r = c.wait_results(1, timeout=90)[0]
        c.note(f"all down: {r['status']} attempts {r['attempts']}")
        expect(r["status"] == "ERROR", f"all down: {r['status']}")
    finally:
        compose("start", "mock-ai-0", "mock-ai-1")
    time.sleep(15)  # NGINX keeps a failed peer out for fail_timeout=10s (finding F6)
    c.login("staff1")
    kind, msg = c.submit_ui([file_for(n) for n in names("back", 6)])
    expect(kind == "success", f"submit after restart: {kind} {msg}")
    rows = c.wait_results(7, timeout=60)  # the ERROR item from the outage + 6 new
    expect(sum(r["status"] == "OK" for r in rows) == 6, f"after restart: {[r['status'] for r in rows]}")
    ups = _upstreams(c)
    c.note(f"upstream rows {ups}")
    bad = [u for u in ups if not re.fullmatch(r"[^\s:]+:\d+", u["up"])]
    expect(len(ups) == 2 and not bad and all(u["state"] == "up" for u in ups), f"upstream rows {ups}")
