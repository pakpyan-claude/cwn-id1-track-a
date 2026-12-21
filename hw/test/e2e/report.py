"""Build test/TEST-REPORT.md from test/e2e/results.json (written by run.py)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

HW = Path(__file__).resolve().parents[2]
MIN20 = [f"TC-R1-{i}" for i in range(1, 7)] + ["TC-R2-1"] + [f"TC-R3-{i}" for i in range(1, 5)] + \
        [f"TC-R4-{i}" for i in range(1, 7)] + ["TC-PRI-1", "TC-PRI-2", "TC-MOCK-1"]
CLASS = {"FAIL": "เว็บผิด (ผลไม่ตรงกับที่คาด) · ต้องตรวจซ้ำว่าเป็นแผนผิดหรือไม่", "ERROR": "สคริปต์ผิด (ชุดทดสอบเองล้ม)"}

# Problems found while building the suite (before the recorded run). Kept here so the report shows them.
FOUND = [
    ("เว็บผิด", "`POST /api/test/reset` ตอบ 500 `deadlock detected` เมื่อเรียกระหว่าง Dispatcher ทำงาน (TC-G1-4 รอบลองแรก)",
     "reset ล็อกตารางก่อนแถว `dispatcher_state` สลับลำดับกับ worker", "ล็อกแถวก่อนตาราง และลองใหม่เมื่อเจอ 40P01 · commit 27d474f"),
    ("เว็บผิด", "`build-stamp` แสดง `commit unknown` ในโหมด docker (FR-14 ต้องมีรหัส commit สั้น)",
     "ภายใน image ไม่มี `.git` และไม่มีคำสั่ง git", "mount `.git` แบบอ่านอย่างเดียว แล้วอ่าน HEAD เอง · commit 27d474f"),
    ("สคริปต์ผิด", "TC-STAMP-1 ผ่านทั้งที่ stamp เป็น `commit unknown`",
     "ตรวจแค่ว่ามีคำว่า commit", "ตรวจ `data-commit` เป็นเลขฐาน 16 ยาว 7 หลักและตรงกับข้อความ"),
    ("แผนผิด", "แผนรุ่นแรกนับรวม 84 Test Case แต่รายการจริงมี 79", "นับผิดตอนสรุป", "แก้ตัวเลขในแผนและเกณฑ์ออกเป็น 79"),
    ("สคริปต์ผิด", "run.py ล้มเมื่อเก็บ GIF นอกโฟลเดอร์ `hw/`", "`relative_to` กับ path นอกโปรเจกต์", "ใช้ path เต็มเมื่ออยู่นอก `hw/`"),
    ("แผนผิด + สคริปต์ผิด", "TC-AUTH-2 (เพิ่มตาม R-15) คาด `/api/auth/me` 401 หลังล็อกอินผิด แต่ได้ 200",
     "ออกแบบให้ endpoint นี้เป็นสาธารณะและตอบ `{\"user\":null}` เมื่อไม่มี session", "แก้ผลที่คาดในแผนและสคริปต์เป็น `{\"user\":null}`"),
    ("สคริปต์ผิด", "TC-RES-2 (เพิ่มตาม R-12) ได้ 429 ที่ชุดที่ 7", "ส่ง 300 ภาพรวดเดียวทำให้งานปกติค้างเกินเพดาน G6 (200) · 429 ถูกต้องตามกติกา",
     "รอให้แต่ละชุดเสร็จก่อนส่งชุดถัดไป"),
    ("สคริปต์ผิด", "run.py ล้มตอนพิมพ์รายละเอียดภาษาไทยเมื่อส่งผลออกไฟล์ (cp1252)", "console ของ Windows ไม่ใช่ UTF-8",
     "ตั้ง stdout/stderr เป็น UTF-8"),
    ("เว็บผิด", "F1 (จากการสำรวจ CH-1): กดส่งงาน 3 ครั้งติดกันได้ 3 ชุดซ้ำ", "ปุ่มถูกปิดหลัง React render ใหม่เท่านั้น",
     "ล็อกด้วย `useRef` ใน `SubmitForm` · commit 3280585 · TC-DUP-1"),
    ("เว็บผิด", "F4 (จากการสำรวจ CH-5): `/telemetry` มีแถว `mock_ai` ค้างหลัง upstream ล่มทั้งหมด",
     "NGINX ส่งชื่อกลุ่มแทนที่อยู่เมื่อไม่มีเครื่องพร้อม และระบบบันทึกเป็น upstream", "บันทึกเฉพาะ `host:port` · commit 3280585 · TC-UP-3"),
    ("สคริปต์ผิด", "TC-UP-3 รอบแรก: คาด 6 แถวแต่มี 7 · รอบสอง: รายการหลังเปิด upstream คืนเป็น `ERROR`",
     "นับแถว `ERROR` จากช่วงล่มไม่ได้ · รอแค่ 5 วินาทีซึ่งสั้นกว่า `fail_timeout=10s` ของ NGINX (บันทึกเป็นข้อสังเกต F6)",
     "นับ 7 แถว · รอ 15 วินาทีก่อนส่งใหม่"),
]


def main() -> None:
    res = json.loads((HW / "test" / "e2e" / "results.json").read_text(encoding="utf-8"))
    rows = list(res.values())
    n = len(rows)
    passed = sum(r["verdict"] == "PASS" for r in rows)
    min_ok = all(res.get(t, {}).get("verdict") == "PASS" for t in MIN20)
    rule_ids = [t for t in res if t.startswith(("TC-R", "TC-PRI", "TC-G"))]
    rule_ok = all(res[t]["verdict"] == "PASS" for t in rule_ids)
    g12 = res.get("TC-G1-2", {}).get("notes", [""])
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HW, capture_output=True, text=True).stdout.strip()
    first = min(r["at_utc"] for r in rows)
    last = max(r["at_utc"] for r in rows)
    big = max(r.get("bytes", 0) for r in rows)
    longest = max(r.get("video_s", 0) for r in rows)
    with_gif = sum(1 for r in rows if r.get("gif") and (HW / r["gif"]).exists())

    out = [f"# Test Report · CoolerCheck (`hw-1a-cy85i0`)", "",
           f"แผน: [TEST-PLAN.md](TEST-PLAN.md) (แก้ตามผลตรวจไขว้ [PLAN-REVIEW.md](PLAN-REVIEW.md)) · ชุดทดสอบ: [`e2e/`](e2e/) (`python test/e2e/run.py`) · ผลดิบ: [`e2e/results.json`](e2e/results.json)", "",
           "| รายการ | ค่า |", "|---|---|",
           f"| รอบที่บันทึก | {first} → {last} (UTC) |",
           f"| เว็บ | `AI_MODE=mock` · `BUG_MODE=0` · `MOCK_DELAY_MS=200` · commit `{commit}` (เห็นใน `build-stamp` ทุก GIF) |",
           f"| เบราว์เซอร์ | Chromium headless (Python Playwright) · viewport 1280×720 |",
           f"| ผล | **ผ่าน {passed} / {n}** · ไม่ผ่าน {sum(r['verdict'] == 'FAIL' for r in rows)} · สคริปต์ล้ม {sum(r['verdict'] == 'ERROR' for r in rows)} |",
           f"| GIF | {with_gif} / {n} ไฟล์ใน `evidence/gif/TC-*.gif` · ใหญ่สุด {big / 1e6:.2f} MB · รวมทุก GIF ใน `evidence/gif/` + `test/evidence/bughunt/gif/` {sum(f.stat().st_size for d in ("evidence/gif", "test/evidence/bughunt/gif") for f in (HW / d).glob("*.gif")) / 1e6:.1f} MB (เพดาน 90 MB) · วิดีโอยาวสุด {longest:.1f} วินาที · 10 fps · กว้าง 960 px |",
           "", "## Exit Criteria", "",
           "| เกณฑ์ | ผล | ผ่าน |", "|---|---|---|",
           f"| รันครบ 100% และมี GIF ทุกข้อ | {n} / {n} รัน · GIF {with_gif} / {n} | {'✅' if with_gif == n else '❌'} |",
           f"| ผ่าน ≥ 95% · ผ่าน 100% ของขั้นต่ำ 20 ข้อและของกติกา G/R | {passed / n * 100:.1f}% · ขั้นต่ำ {'ครบ' if min_ok else 'ไม่ครบ'} · กติกา {sum(res[t]['verdict'] == 'PASS' for t in rule_ids)} / {len(rule_ids)} | {'✅' if passed / n >= 0.95 and min_ok and rule_ok else '❌'} |",
           f"| ข้อไม่ผ่านจัดสาเหตุครบ · เว็บผิดรุนแรงสูงค้าง 0 | ไม่ผ่านในรอบนี้ {n - passed} ข้อ · ปัญหาที่พบระหว่างสร้างชุดทดสอบจัดสาเหตุครบและแก้แล้ว (ข้อด้านล่าง) | {'✅' if passed == n else '❌'} |",
           f"| TC-G1-2 สถานะสุดท้ายครบ 30 รายการ ≤ 60 วินาที | {' '.join(g12)} | {'✅' if res.get('TC-G1-2', {}).get('verdict') == 'PASS' else '❌'} |",
           "", "## ผลราย Test Case", "",
           "| รหัส | สิ่งที่ทดสอบ | ผล | เวลา (s) | สิ่งที่เห็น | GIF |", "|---|---|---|---|---|---|"]
    for r in rows:
        mark = {"PASS": "✅ ผ่าน", "FAIL": "❌ ไม่ผ่าน", "ERROR": "⚠️ สคริปต์ล้ม"}[r["verdict"]]
        seen = " · ".join(r["notes"])[:220].replace("|", "/") or "—"
        if r["detail"]:
            seen = f"{r['detail'][:200]} · {seen}".replace("|", "/")
        gif = f"[GIF](../{r['gif']})" if r.get("gif") else "—"
        out.append(f"| {r['id']} | {r['title'].replace('|', '/')} | {mark} | {r['seconds']} | {seen} | {gif} |")

    fails = [r for r in rows if r["verdict"] != "PASS"]
    out += ["", "## ข้อที่ไม่ผ่านในรอบที่บันทึก", ""]
    if fails:
        out += ["| รหัส | สาเหตุ | รายละเอียด |", "|---|---|---|"]
        out += [f"| {r['id']} | {CLASS[r['verdict']]} | {r['detail'][:300]} |" for r in fails]
    else:
        out.append("ไม่มี (ผ่านทุกข้อ)")
    out += ["", "## ปัญหาที่พบระหว่างสร้างและรันชุดทดสอบ (ก่อนรอบที่บันทึก)", "",
            "| สาเหตุ | อาการ | ต้นเหตุ | การแก้ |", "|---|---|---|---|"]
    out += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in FOUND]
    out += ["", "## ข้อจำกัด", "",
            "- ไม่มี Test Case ของ `dayOf()` ที่เส้น 17:00 UTC (ต้องเปลี่ยนเวลาระบบ) · ตรวจได้เฉพาะระดับฟังก์ชัน",
            "- mock ตอบ `conf` 0.9 ทุกกรอบ จึงไม่ได้ทดสอบการกรอง `conf_threshold` (FR-08) ในระยะนี้ · ครอบคลุมด้วย C2 บน GPU",
            "- TC-G5-5…7 รอคำตอบ 59–61 วินาทีต่อครั้ง GIF จึงถูกเร่งให้ยาวไม่เกิน 20 วินาที (ดูคอลัมน์ speed ใน results.json)",
            "- ข้อที่ตรวจผ่าน HTTP (TC-G6-5 · TC-G6-6 · TC-G8-2 (ประวัติ) · TC-G12-6 · TC-SEC-1 · TC-G8-5 · TC-G8-6 · TC-G11-1 · TC-G12-2 · TC-G12-3 · TC-KEY-1 · TC-API-1 · TC-HEALTH-1) แสดงคำขอและผลบนหน้าผลตรวจของชุดทดสอบใน GIF",
            ""]
    (HW / "test" / "TEST-REPORT.md").write_text("\n".join(out), encoding="utf-8", newline="\n")
    print(f"TEST-REPORT.md: {passed}/{n} pass, gifs {with_gif}")


if __name__ == "__main__":
    main()
