# Test Report · CoolerCheck (`hw-1a-cy85i0`)

แผน: [TEST-PLAN.md](TEST-PLAN.md) (แก้ตามผลตรวจไขว้ [PLAN-REVIEW.md](PLAN-REVIEW.md)) · ชุดทดสอบ: [`e2e/`](e2e/) (`python test/e2e/run.py`) · ผลดิบ: [`e2e/results.json`](e2e/results.json)

| รายการ | ค่า |
|---|---|
| รอบที่บันทึก | 2026-12-21T08:56:45Z → 2026-12-21T09:10:23Z (UTC) |
| เว็บ | `AI_MODE=mock` · `BUG_MODE=0` · `MOCK_DELAY_MS=200` · commit `3280585` (เห็นใน `build-stamp` ทุก GIF) |
| เบราว์เซอร์ | Chromium headless (Python Playwright) · viewport 1280×720 |
| ผล | **ผ่าน 91 / 91** · ไม่ผ่าน 0 · สคริปต์ล้ม 0 |
| GIF | 91 / 91 ไฟล์ใน `evidence/gif/TC-*.gif` · ใหญ่สุด 2.95 MB · รวมทุก GIF ใน `evidence/gif/` + `test/evidence/bughunt/gif/` 70.4 MB (เพดาน 90 MB) · วิดีโอยาวสุด 204.1 วินาที · 10 fps · กว้าง 960 px |

## Exit Criteria

| เกณฑ์ | ผล | ผ่าน |
|---|---|---|
| รันครบ 100% และมี GIF ทุกข้อ | 91 / 91 รัน · GIF 91 / 91 | ✅ |
| ผ่าน ≥ 95% · ผ่าน 100% ของขั้นต่ำ 20 ข้อและของกติกา G/R | 100.0% · ขั้นต่ำ ครบ · กติกา 76 / 76 | ✅ |
| ข้อไม่ผ่านจัดสาเหตุครบ · เว็บผิดรุนแรงสูงค้าง 0 | ไม่ผ่านในรอบนี้ 0 ข้อ · ปัญหาที่พบระหว่างสร้างชุดทดสอบจัดสาเหตุครบและแก้แล้ว (ข้อด้านล่าง) | ✅ |
| TC-G1-2 สถานะสุดท้ายครบ 30 รายการ ≤ 60 วินาที | 30 final in 1.6s | ✅ |

## ผลราย Test Case

| รหัส | สิ่งที่ทดสอบ | ผล | เวลา (s) | สิ่งที่เห็น | GIF |
|---|---|---|---|---|---|
| TC-R1-1 | a3_f3_s3.jpg (T 9) → ALERT | ✅ ผ่าน | 2.4 | a3_f3_s3.jpg -> ALERT (attempts 1, upstream 172.18.0.3:8000) | [GIF](../evidence/gif/TC-R1-1.gif) |
| TC-R1-2 | a4_f3_s3.jpg (T 10) → WARN | ✅ ผ่าน | 2.2 | a4_f3_s3.jpg -> WARN (attempts 1, upstream 172.18.0.4:8000) | [GIF](../evidence/gif/TC-R1-2.gif) |
| TC-R1-3 | a5_f3_s3.jpg (T 11) → WARN | ✅ ผ่าน | 2.2 | a5_f3_s3.jpg -> WARN (attempts 1, upstream 172.18.0.3:8000) | [GIF](../evidence/gif/TC-R1-3.gif) |
| TC-R1-4 | a7_f6_s6.jpg (T 19) → WARN | ✅ ผ่าน | 2.3 | a7_f6_s6.jpg -> WARN (attempts 1, upstream 172.18.0.4:8000) | [GIF](../evidence/gif/TC-R1-4.gif) |
| TC-R1-5 | a8_f6_s6.jpg (T 20) → OK | ✅ ผ่าน | 2.2 | a8_f6_s6.jpg -> OK (attempts 1, upstream 172.18.0.3:8000) | [GIF](../evidence/gif/TC-R1-5.gif) |
| TC-R1-6 | a9_f6_s6.jpg (T 21) → OK | ✅ ผ่าน | 2.2 | a9_f6_s6.jpg -> OK (attempts 1, upstream 172.18.0.4:8000) | [GIF](../evidence/gif/TC-R1-6.gif) |
| TC-R2-1 | a12_f12_s0.jpg (N 0) → ALERT | ✅ ผ่าน | 3.2 | a12_f12_s0.jpg -> ALERT (attempts 1, upstream 172.18.0.3:8000) | [GIF](../evidence/gif/TC-R2-1.gif) |
| TC-R3-1 | a12_f12_s1.jpg (N 1) → WARN | ✅ ผ่าน | 2.2 | a12_f12_s1.jpg -> WARN (attempts 1, upstream 172.18.0.4:8000) | [GIF](../evidence/gif/TC-R3-1.gif) |
| TC-R3-2 | a12_f12_s2.jpg (N 2) → WARN | ✅ ผ่าน | 2.2 | a12_f12_s2.jpg -> WARN (attempts 1, upstream 172.18.0.3:8000) | [GIF](../evidence/gif/TC-R3-2.gif) |
| TC-R3-3 | a12_f12_s3.jpg (N 3) → OK | ✅ ผ่าน | 3.2 | a12_f12_s3.jpg -> OK (attempts 1, upstream 172.18.0.4:8000) | [GIF](../evidence/gif/TC-R3-3.gif) |
| TC-R3-4 | a12_f12_s4.jpg (N 4) → OK | ✅ ผ่าน | 2.2 | a12_f12_s4.jpg -> OK (attempts 1, upstream 172.18.0.3:8000) | [GIF](../evidence/gif/TC-R3-4.gif) |
| TC-R4-1 | a0_f0_s0.jpg (T 0) → INVALID | ✅ ผ่าน | 2.2 | a0_f0_s0.jpg -> INVALID (attempts 1, upstream 172.18.0.4:8000) | [GIF](../evidence/gif/TC-R4-1.gif) |
| TC-R4-2 | a1_f0_s0.jpg (T 1) → ALERT | ✅ ผ่าน | 3.2 | a1_f0_s0.jpg -> ALERT (attempts 1, upstream 172.18.0.3:8000) | [GIF](../evidence/gif/TC-R4-2.gif) |
| TC-R4-3 | a1_f1_s0.jpg (T 2) → ALERT | ✅ ผ่าน | 2.2 | a1_f1_s0.jpg -> ALERT (attempts 1, upstream 172.18.0.4:8000) | [GIF](../evidence/gif/TC-R4-3.gif) |
| TC-R4-4 | a20_f18_s6.jpg (T 44) → OK | ✅ ผ่าน | 2.2 | a20_f18_s6.jpg -> OK (attempts 1, upstream 172.18.0.3:8000) | [GIF](../evidence/gif/TC-R4-4.gif) |
| TC-R4-5 | a20_f19_s6.jpg (T 45) → OK | ✅ ผ่าน | 2.3 | a20_f19_s6.jpg -> OK (attempts 1, upstream 172.18.0.4:8000) | [GIF](../evidence/gif/TC-R4-5.gif) |
| TC-R4-6 | a20_f20_s6.jpg (T 46) → INVALID | ✅ ผ่าน | 2.2 | a20_f20_s6.jpg -> INVALID (attempts 1, upstream 172.18.0.3:8000) | [GIF](../evidence/gif/TC-R4-6.gif) |
| TC-PRI-1 | a0_f0_s0_pri.jpg (R4 > R2) → INVALID | ✅ ผ่าน | 2.2 | a0_f0_s0_pri.jpg -> INVALID (attempts 1, upstream 172.18.0.4:8000) | [GIF](../evidence/gif/TC-PRI-1.gif) |
| TC-PRI-2 | a30_f15_s1.jpg (R4 > R3) → INVALID | ✅ ผ่าน | 2.2 | a30_f15_s1.jpg -> INVALID (attempts 1, upstream 172.18.0.3:8000) | [GIF](../evidence/gif/TC-PRI-2.gif) |
| TC-PRI-3 | a3_f3_s3_pri.jpg (R1 ALERT) → ALERT | ✅ ผ่าน | 2.2 | a3_f3_s3_pri.jpg -> ALERT (attempts 1, upstream 172.18.0.4:8000) | [GIF](../evidence/gif/TC-PRI-3.gif) |
| TC-PRI-4 | a3_f3_s2.jpg (R1 ALERT > R3 WARN) → ALERT | ✅ ผ่าน | 2.3 | a3_f3_s2.jpg -> ALERT (attempts 1, upstream 172.18.0.3:8000) | [GIF](../evidence/gif/TC-PRI-4.gif) |
| TC-MOCK-1 | cooler.jpg (default 8·8·8) → OK | ✅ ผ่าน | 2.3 | cooler.jpg -> OK (attempts 1, upstream 172.18.0.4:8000) | [GIF](../evidence/gif/TC-MOCK-1.gif) |
| TC-MOCK-2 | a9_f7_s5_a.jpg (suffix) → OK | ✅ ผ่าน | 2.2 | a9_f7_s5_a.jpg -> OK (attempts 1, upstream 172.18.0.3:8000) | [GIF](../evidence/gif/TC-MOCK-2.gif) |
| TC-MOCK-3 | a9_f7_s5.png (PNG) → OK | ✅ ผ่าน | 3.2 | a9_f7_s5.png -> OK (attempts 1, upstream 172.18.0.4:8000) | [GIF](../evidence/gif/TC-MOCK-3.gif) |
| TC-G1-1 | ชุดปกติ 29 ไฟล์ → รับ 29 แถว | ✅ ผ่าน | 1.1 | — | [GIF](../evidence/gif/TC-G1-1.gif) |
| TC-G1-2 | ชุดปกติ 30 ไฟล์ → รับ · สถานะสุดท้ายครบใน 60 วินาที | ✅ ผ่าน | 2.2 | 30 final in 1.6s | [GIF](../evidence/gif/TC-G1-2.gif) |
| TC-G1-3 | ชุดปกติ 31 ไฟล์ → ปฏิเสธทั้งชุด | ✅ ผ่าน | 3.3 | error: ส่งได้ครั้งละไม่เกิน 30 ภาพ (เลือกมา 31 ภาพ) | [GIF](../evidence/gif/TC-G1-3.gif) |
| TC-G1-4 | ไม่เลือกไฟล์ → ปฏิเสธ | ✅ ผ่าน | 2.1 | submit-error 1 · submit-success 0 · browser validation blocks False | [GIF](../evidence/gif/TC-G1-4.gif) |
| TC-G1-5 | ชุด 1 ไฟล์ → รับ | ✅ ผ่าน | 1.0 | — | [GIF](../evidence/gif/TC-G1-5.gif) |
| TC-G2-1 | JPG 5,242,879 ไบต์ → รับ | ✅ ผ่าน | 1.8 | — | [GIF](../evidence/gif/TC-G2-1.gif) |
| TC-G2-2 | JPG 5,242,880 ไบต์ → รับ | ✅ ผ่าน | 1.9 | — | [GIF](../evidence/gif/TC-G2-2.gif) |
| TC-G2-3 | JPG 5,242,881 ไบต์ + JPG ปกติ → ปฏิเสธทั้งชุด | ✅ ผ่าน | 4.0 | error: ไฟล์ size_5242881_a8_f6_s6.jpg มีขนาด 5242881 ไบต์ เกิน 5242880 ไบต์ (5 MB) | [GIF](../evidence/gif/TC-G2-3.gif) |
| TC-G2-4 | GIF + JPG → ปฏิเสธทั้งชุด | ✅ ผ่าน | 3.2 | error: ไฟล์ a8_f6_s6.gif ไม่ใช่ภาพ JPG หรือ PNG | [GIF](../evidence/gif/TC-G2-4.gif) |
| TC-G2-5 | ไฟล์ข้อความนามสกุล .jpg → ปฏิเสธ | ✅ ผ่าน | 3.2 | error: ไฟล์ fake_a8_f6_s6.jpg ไม่ใช่ภาพ JPG หรือ PNG | [GIF](../evidence/gif/TC-G2-5.gif) |
| TC-G3-1 | ด่วน 4 ไฟล์ → รับ · data-urgent=true | ✅ ผ่าน | 1.1 | — | [GIF](../evidence/gif/TC-G3-1.gif) |
| TC-G3-2 | ด่วน 5 ไฟล์ → รับ · data-urgent=true | ✅ ผ่าน | 1.1 | — | [GIF](../evidence/gif/TC-G3-2.gif) |
| TC-G3-3 | ด่วน 6 ไฟล์ → ปฏิเสธทั้งชุด | ✅ ผ่าน | 3.3 | error: ชุดด่วนมีได้ไม่เกิน 5 ภาพ (เลือกมา 6 ภาพ) | [GIF](../evidence/gif/TC-G3-3.gif) |
| TC-G4-1 | ปกติ 10 → ด่วน 5 → ด่วน 5 → ด่วน 4 : ปกติ 1 | ✅ ผ่าน | 4.5 | seq order UUUUNUUUUNUUNNNNNNNN (expected UUUUNUUUUNUUNNNNNNNN) | [GIF](../evidence/gif/TC-G4-1.gif) |
| TC-G4-2 | ด่วน 5 + ด่วน 5 ไม่มีปกติ → ด่วน 10 ติดกัน | ✅ ผ่าน | 3.4 | seq order UUUUUUUUUU (expected UUUUUUUUUU) | [GIF](../evidence/gif/TC-G4-2.gif) |
| TC-G4-3 | ปกติ 3 → ด่วน 3 → ด่วน 3 · ปกติ 3 | ✅ ผ่าน | 3.3 | seq order UUUNNN (expected UUUNNN) | [GIF](../evidence/gif/TC-G4-3.gif) |
| TC-G4-4 | ปกติ 2 → ด่วน 5 → ด่วน 5 | ✅ ผ่าน | 3.4 | seq order UUUUNUUUUNUU (expected UUUUNUUUUNUU) | [GIF](../evidence/gif/TC-G4-4.gif) |
| TC-G5-1 | fail2 → OK · attempts 3 | ✅ ผ่าน | 4.4 | a3_f3_s3.jpg=ALERT/1 · a9_f6_s6.jpg=OK/1 · a8_f6_s6_poison.jpg=ERROR/3 · a8_f6_s6_fail2.jpg=OK/3 | [GIF](../evidence/gif/TC-G5-1.gif) |
| TC-G5-2 | poison → ERROR · attempts 3 | ✅ ผ่าน | 4.4 | a3_f3_s3.jpg=ALERT/1 · a9_f6_s6.jpg=OK/1 · a8_f6_s6_poison.jpg=ERROR/3 · a8_f6_s6_fail2.jpg=OK/3 | [GIF](../evidence/gif/TC-G5-2.gif) |
| TC-G5-3 | รายการปกติในชุดเดียวกัน → OK · ALERT · attempts 1 | ✅ ผ่าน | 4.3 | a3_f3_s3.jpg=ALERT/1 · a9_f6_s6.jpg=OK/1 · a8_f6_s6_poison.jpg=ERROR/3 · a8_f6_s6_fail2.jpg=OK/3 | [GIF](../evidence/gif/TC-G5-3.gif) |
| TC-G5-4 | ส่ง poison ซ้ำ → รายการใหม่ ERROR · รายการเดิมไม่เปลี่ยน | ✅ ผ่าน | 6.9 | old ERROR/3 · new ERROR/3 | [GIF](../evidence/gif/TC-G5-4.gif) |
| TC-G6-1 | P = 199 → รับทุกชุด · telemetry-pending 199 | ✅ ผ่าน | 3.1 | pending 199 | [GIF](../evidence/gif/TC-G6-1.gif) |
| TC-G6-2 | P + n = 200 → รับ · pending 200 | ✅ ผ่าน | 3.7 | success HTTP 201 | [GIF](../evidence/gif/TC-G6-2.gif) |
| TC-G6-3 | P + n = 201 → 429 · Retry-After 60 | ✅ ผ่าน | 1.2 | error HTTP 429 Retry-After 60: งานปกติที่ค้างอยู่ 200 ภาพ รวมกับชุดนี้ 1 ภาพ เกิน 200 ภาพ · โปรดลองใหม่ใน 60 วินาที | [GIF](../evidence/gif/TC-G6-3.gif) |
| TC-G6-4 | ที่ P = 200 ส่งด่วน 5 → รับ | ✅ ผ่าน | 1.3 | success HTTP 201 | [GIF](../evidence/gif/TC-G6-4.gif) |
| TC-G6-5 | P = 192 ส่งปกติ 17 → 429 · Retry-After 120 | ✅ ผ่าน | 3.3 | — | [GIF](../evidence/gif/TC-G6-5.gif) |
| TC-G8-1 | เหตุผล 9 ตัวอักษร → ปฏิเสธ | ✅ ผ่าน | 5.7 | reason 9 code points · accepted False เหตุผลต้องยาวอย่างน้อย 10 ตัวอักษร (ตอนนี้ 9 ตัวอักษร) · status OK original OK | [GIF](../evidence/gif/TC-G8-1.gif) |
| TC-G8-2 | เหตุผล 10 ตัวอักษร → รับ · เก็บสถานะเดิม ผู้แก้ และเวลา | ✅ ผ่าน | 8.2 | reason 10 code points · accepted True  · status WARN original OK · history HTTP 200: by reviewer1 · at 2026-12-21T08:59:40.472Z · old OK → new WARN | [GIF](../evidence/gif/TC-G8-2.gif) |
| TC-G8-3 | เหตุผล 11 ตัวอักษร → รับ | ✅ ผ่าน | 5.5 | reason 11 code points · accepted True  · status WARN original OK | [GIF](../evidence/gif/TC-G8-3.gif) |
| TC-G8-4 | เหตุผลมีช่องว่างหัวท้าย เหลือ 6 → ปฏิเสธ | ✅ ผ่าน | 5.6 | reason 6 code points · accepted False เหตุผลต้องยาวอย่างน้อย 10 ตัวอักษร (ตอนนี้ 6 ตัวอักษร) · status OK original OK | [GIF](../evidence/gif/TC-G8-4.gif) |
| TC-G8-5 | staff1 → ไม่มีปุ่มแก้ผล · API 403 | ✅ ผ่าน | 3.6 | override-open buttons 0 · API HTTP 403 | [GIF](../evidence/gif/TC-G8-5.gif) |
| TC-G8-6 | admin1 → API แก้ผล 403 | ✅ ผ่าน | 3.6 | — | [GIF](../evidence/gif/TC-G8-6.gif) |
| TC-G9-1 | OK 3 · WARN 2 → 60.0 · ไม่แดง | ✅ ผ่าน | 3.7 | U1 ok_rate 60.0 · alert none · total 5 | [GIF](../evidence/gif/TC-G9-1.gif) |
| TC-G9-2 | OK 82 · WARN 55 → 59.9 · แดง | ✅ ผ่าน | 7.2 | U1 ok_rate 59.9 · alert red · total 137 | [GIF](../evidence/gif/TC-G9-2.gif) |
| TC-G9-3 | OK 83 · WARN 55 → 60.1 · ไม่แดง | ✅ ผ่าน | 7.3 | U1 ok_rate 60.1 · alert none · total 138 | [GIF](../evidence/gif/TC-G9-3.gif) |
| TC-G9-4 | OK 1 · WARN 15 → 6.3 (ปัดครึ่งขึ้น) · แดง | ✅ ผ่าน | 4.0 | U1 ok_rate 6.3 · alert red · total 16 | [GIF](../evidence/gif/TC-G9-4.gif) |
| TC-G9-5 | INVALID 2 · ERROR 1 → NA · total 3 | ✅ ผ่าน | 4.7 | U1 ok_rate NA · alert none · total 3 | [GIF](../evidence/gif/TC-G9-5.gif) |
| TC-G9-6 | OK 3 · WARN 2 · INVALID 4 · ERROR 1 → 60.0 · total 10 | ✅ ผ่าน | 4.7 | U1 ok_rate 60.0 · alert none · total 10 | [GIF](../evidence/gif/TC-G9-6.gif) |
| TC-G9-7 | แก้ OK 1 รายการเป็น WARN → 40.0 · แดง | ✅ ผ่าน | 5.8 | after override U1 ok_rate 40.0 · alert red | [GIF](../evidence/gif/TC-G9-7.gif) |
| TC-G9-8 | U2 ไม่ส่ง → total 0 · NA | ✅ ผ่าน | 2.6 | U2 {'rate': 'NA', 'alert': 'none', 'total': '0', 'date': '2026-12-21'} | [GIF](../evidence/gif/TC-G9-8.gif) |
| TC-G11-1 | ดาวน์โหลด CSV → หัวคอลัมน์และแถว U1 ตรงกับรายงาน | ✅ ผ่าน | 7.6 | csv header date,unit,total,ok,warn,alert,invalid,error,ok_rate · U1 row ['2026-12-21,U1,10,3,2,0,4,1,60.0'] | [GIF](../evidence/gif/TC-G11-1.gif) |
| TC-G12-1 | staff2 ไม่เห็นผลของ U1 | ✅ ผ่าน | 2.6 | staff2 sees 0 rows, U1 rows 0 | [GIF](../evidence/gif/TC-G12-1.gif) |
| TC-G12-2 | admin1 เปิด /submit และเรียก API ส่งชุด → ถูกกัน | ✅ ผ่าน | 3.9 | — | [GIF](../evidence/gif/TC-G12-2.gif) |
| TC-G12-3 | staff1 เปิด /telemetry และ /report → ถูกกัน | ✅ ผ่าน | 4.8 | — | [GIF](../evidence/gif/TC-G12-3.gif) |
| TC-G12-4 | reviewer1 เห็นทั้ง U1 และ U2 | ✅ ผ่าน | 1.6 | reviewer1 units ['U1', 'U2'] | [GIF](../evidence/gif/TC-G12-4.gif) |
| TC-G12-5 | ไม่ล็อกอิน เปิด /results → /login | ✅ ผ่าน | 1.9 | url http://127.0.0.1:3430/login | [GIF](../evidence/gif/TC-G12-5.gif) |
| TC-AUTH-1 | ล็อกอิน 4 บัญชี → หน้าแรกตามบทบาท · ออกจากระบบได้ | ✅ ผ่าน | 1.6 | staff1 → /submit (staff1 · staff · U1) · staff2 → /submit (staff2 · staff · U2) · reviewer1 → /results (reviewer1 · reviewer) · admin1 → /telemetry (admin1 · admin) | [GIF](../evidence/gif/TC-AUTH-1.gif) |
| TC-AUTH-2 | รหัสผ่านผิด → login-error | ✅ ผ่าน | 1.3 | url http://127.0.0.1:3430/login · ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง · session cookie False · /api/auth/me 200 user=None | [GIF](../evidence/gif/TC-AUTH-2.gif) |
| TC-UP-1 | 30 ไฟล์ → ทั้ง 2 upstream รับงาน | ✅ ผ่าน | 6.0 | upstream rows [{'up': '172.18.0.3:8000', 'state': 'up', 'count': 15}, {'up': '172.18.0.4:8000', 'state': 'up', 'count': 15}] · nginx upstream addrs (last 200 lines) ['172.18.0.3:8000', '172.18.0.4:8000'] | [GIF](../evidence/gif/TC-UP-1.gif) |
| TC-UP-2 | หยุด mock-ai-1 → งานไม่ ERROR · mock-ai-1 down | ✅ ผ่าน | 18.7 | ERROR 0 / 20 · upstreams [{'up': '172.18.0.3:8000', 'state': 'down', 'count': 4}, {'up': '172.18.0.4:8000', 'state': 'up', 'count': 20}] | [GIF](../evidence/gif/TC-UP-2.gif) |
| TC-KEY-1 | NGINX ไม่มี Authorization → 401 | ✅ ผ่าน | 2.8 | — | [GIF](../evidence/gif/TC-KEY-1.gif) |
| TC-STAMP-1 | build-stamp ครบทุกหน้า | ✅ ผ่าน | 7.0 | staff1/submit: hw-1a-cy85i0
AI_MODE=mock
commit 3280585
2026-12-21 09:02:10 UTC / staff1/results: hw-1a-cy85i0
AI_MODE=mock
commit 3280585
2026-12-21 09:02:12 UTC / reviewer1/results: hw-1a-cy85i0
AI_MODE=mock
commit 328 | [GIF](../evidence/gif/TC-STAMP-1.gif) |
| TC-TEL-1 | พัก Dispatcher มีงานปกติ 7 → telemetry-pending 7 | ✅ ผ่าน | 3.0 | pending 7 · paused true | [GIF](../evidence/gif/TC-TEL-1.gif) |
| TC-API-1 | API ทดสอบไม่มี key หรือ key ผิด → ปฏิเสธ · ข้อมูลไม่ถูกลบ | ✅ ผ่าน | 4.7 | — | [GIF](../evidence/gif/TC-API-1.gif) |
| TC-HEALTH-1 | GET /api/health → 200 | ✅ ผ่าน | 2.8 | — | [GIF](../evidence/gif/TC-HEALTH-1.gif) |
| TC-RES-1 | results-summary และข้อมูลทุกแถว | ✅ ผ่าน | 3.8 | summary count 4 pending 0 · statuses {'ALERT': 1, 'WARN': 1, 'OK': 2} | [GIF](../evidence/gif/TC-RES-1.gif) |
| TC-G1-6 | ชุดปกติ 2 ไฟล์ → รับ 2 แถว (R-01) | ✅ ผ่าน | 1.0 | — | [GIF](../evidence/gif/TC-G1-6.gif) |
| TC-G5-5 | ตอบใน 59 วินาที → สำเร็จครั้งแรก (R-03) | ✅ ผ่าน | 78.2 | mock delay 59s → OK attempts 1 after 62s | [GIF](../evidence/gif/TC-G5-5.gif) |
| TC-G5-6 | ตอบใน 60 วินาที → สำเร็จครั้งแรก (R-03) | ✅ ผ่าน | 77.7 | mock delay 60s → OK attempts 1 after 62s | [GIF](../evidence/gif/TC-G5-6.gif) |
| TC-G5-7 | ตอบใน 61 วินาที → timeout ทุกครั้ง → ERROR · attempts 3 (R-03) | ✅ ผ่าน | 203.1 | mock delay 61s → ERROR attempts 3 after 185s | [GIF](../evidence/gif/TC-G5-7.gif) |
| TC-G6-6 | P = 192 ส่งปกติ 16 (P + n = 208) → 429 · Retry-After 60 (R-04) | ✅ ผ่าน | 3.2 | — | [GIF](../evidence/gif/TC-G6-6.gif) |
| TC-G9-9 | OK 3 · WARN 1 · ALERT 1 → 60.0 (ตัวหารรวม ALERT) (R-08) | ✅ ผ่าน | 3.9 | U1 ok_rate 60.0 · alert none · total 5 | [GIF](../evidence/gif/TC-G9-9.gif) |
| TC-G12-6 | admin1 เปิด /results และ /report → ถูกกัน (R-10) | ✅ ผ่าน | 4.9 | — | [GIF](../evidence/gif/TC-G12-6.gif) |
| TC-RES-2 | 300 รายการแสดงครบในหน้าเดียว (R-12) | ✅ ผ่าน | 19.3 | rows on one page 300 · pager links 0 | [GIF](../evidence/gif/TC-RES-2.gif) |
| TC-SEC-1 | ไม่มี API key / token ใน git ทุก branch ทุก commit (R-18 · NFR-06) | ✅ ผ่าน | 8.5 | 4 secrets · 35 commits · refs ['evidence-live', 'main', 'origin/evidence-live', 'origin/main'] · hits {'AI_API_KEY': 0, 'VAST_API_KEY': 0, 'ROBOFLOW_API_KEY': 0, 'HF_TOKEN': 0} | [GIF](../evidence/gif/TC-SEC-1.gif) |
| TC-DUP-1 | กดส่งงาน 3 ครั้งติดกัน → ได้ 1 ชุด (F1) | ✅ ผ่าน | 4.8 | batches 1 · rows 2 | [GIF](../evidence/gif/TC-DUP-1.gif) |
| TC-UP-3 | upstream ล่มทั้งหมดแล้วกลับมา → /telemetry มี 2 แถว ไม่มีแถวชื่อกลุ่ม (F4) | ✅ ผ่าน | 27.5 | all down: ERROR attempts 3 · upstream rows [{'up': '172.18.0.3:8000', 'state': 'up', 'count': 3}, {'up': '172.18.0.4:8000', 'state': 'up', 'count': 5}] | [GIF](../evidence/gif/TC-UP-3.gif) |

## ข้อที่ไม่ผ่านในรอบที่บันทึก

ไม่มี (ผ่านทุกข้อ)

## ปัญหาที่พบระหว่างสร้างและรันชุดทดสอบ (ก่อนรอบที่บันทึก)

| สาเหตุ | อาการ | ต้นเหตุ | การแก้ |
|---|---|---|---|
| เว็บผิด | `POST /api/test/reset` ตอบ 500 `deadlock detected` เมื่อเรียกระหว่าง Dispatcher ทำงาน (TC-G1-4 รอบลองแรก) | reset ล็อกตารางก่อนแถว `dispatcher_state` สลับลำดับกับ worker | ล็อกแถวก่อนตาราง และลองใหม่เมื่อเจอ 40P01 · commit 27d474f |
| เว็บผิด | `build-stamp` แสดง `commit unknown` ในโหมด docker (FR-14 ต้องมีรหัส commit สั้น) | ภายใน image ไม่มี `.git` และไม่มีคำสั่ง git | mount `.git` แบบอ่านอย่างเดียว แล้วอ่าน HEAD เอง · commit 27d474f |
| สคริปต์ผิด | TC-STAMP-1 ผ่านทั้งที่ stamp เป็น `commit unknown` | ตรวจแค่ว่ามีคำว่า commit | ตรวจ `data-commit` เป็นเลขฐาน 16 ยาว 7 หลักและตรงกับข้อความ |
| แผนผิด | แผนรุ่นแรกนับรวม 84 Test Case แต่รายการจริงมี 79 | นับผิดตอนสรุป | แก้ตัวเลขในแผนและเกณฑ์ออกเป็น 79 |
| สคริปต์ผิด | run.py ล้มเมื่อเก็บ GIF นอกโฟลเดอร์ `hw/` | `relative_to` กับ path นอกโปรเจกต์ | ใช้ path เต็มเมื่ออยู่นอก `hw/` |
| แผนผิด + สคริปต์ผิด | TC-AUTH-2 (เพิ่มตาม R-15) คาด `/api/auth/me` 401 หลังล็อกอินผิด แต่ได้ 200 | ออกแบบให้ endpoint นี้เป็นสาธารณะและตอบ `{"user":null}` เมื่อไม่มี session | แก้ผลที่คาดในแผนและสคริปต์เป็น `{"user":null}` |
| สคริปต์ผิด | TC-RES-2 (เพิ่มตาม R-12) ได้ 429 ที่ชุดที่ 7 | ส่ง 300 ภาพรวดเดียวทำให้งานปกติค้างเกินเพดาน G6 (200) · 429 ถูกต้องตามกติกา | รอให้แต่ละชุดเสร็จก่อนส่งชุดถัดไป |
| สคริปต์ผิด | run.py ล้มตอนพิมพ์รายละเอียดภาษาไทยเมื่อส่งผลออกไฟล์ (cp1252) | console ของ Windows ไม่ใช่ UTF-8 | ตั้ง stdout/stderr เป็น UTF-8 |
| เว็บผิด | F1 (จากการสำรวจ CH-1): กดส่งงาน 3 ครั้งติดกันได้ 3 ชุดซ้ำ | ปุ่มถูกปิดหลัง React render ใหม่เท่านั้น | ล็อกด้วย `useRef` ใน `SubmitForm` · commit 3280585 · TC-DUP-1 |
| เว็บผิด | F4 (จากการสำรวจ CH-5): `/telemetry` มีแถว `mock_ai` ค้างหลัง upstream ล่มทั้งหมด | NGINX ส่งชื่อกลุ่มแทนที่อยู่เมื่อไม่มีเครื่องพร้อม และระบบบันทึกเป็น upstream | บันทึกเฉพาะ `host:port` · commit 3280585 · TC-UP-3 |
| สคริปต์ผิด | TC-UP-3 รอบแรก: คาด 6 แถวแต่มี 7 · รอบสอง: รายการหลังเปิด upstream คืนเป็น `ERROR` | นับแถว `ERROR` จากช่วงล่มไม่ได้ · รอแค่ 5 วินาทีซึ่งสั้นกว่า `fail_timeout=10s` ของ NGINX (บันทึกเป็นข้อสังเกต F6) | นับ 7 แถว · รอ 15 วินาทีก่อนส่งใหม่ |

## ข้อจำกัด

- ไม่มี Test Case ของ `dayOf()` ที่เส้น 17:00 UTC (ต้องเปลี่ยนเวลาระบบ) · ตรวจได้เฉพาะระดับฟังก์ชัน
- mock ตอบ `conf` 0.9 ทุกกรอบ จึงไม่ได้ทดสอบการกรอง `conf_threshold` (FR-08) ในระยะนี้ · ครอบคลุมด้วย C2 บน GPU
- TC-G5-5…7 รอคำตอบ 59–61 วินาทีต่อครั้ง GIF จึงถูกเร่งให้ยาวไม่เกิน 20 วินาที (ดูคอลัมน์ speed ใน results.json)
- ข้อที่ตรวจผ่าน HTTP (TC-G6-5 · TC-G6-6 · TC-G8-2 (ประวัติ) · TC-G12-6 · TC-SEC-1 · TC-G8-5 · TC-G8-6 · TC-G11-1 · TC-G12-2 · TC-G12-3 · TC-KEY-1 · TC-API-1 · TC-HEALTH-1) แสดงคำขอและผลบนหน้าผลตรวจของชุดทดสอบใน GIF
