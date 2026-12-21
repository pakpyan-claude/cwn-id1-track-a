# Test Plan · CoolerCheck (`hw-1a-cy85i0`)

ผู้เขียน: Claude Code (Opus 5.5) · ผู้ตรวจไขว้: ดู [PLAN-REVIEW.md](PLAN-REVIEW.md)

## 1. ขอบเขต

| ทดสอบ | ไม่ทดสอบในแผนนี้ |
|---|---|
| เว็บโหมดจำลอง (`AI_MODE=mock`) ทุกหน้า: `/login` · `/submit` · `/results` · `/report` · `/telemetry` | คุณภาพโมเดลจริงและความจุ GPU (ระยะ C · `results/quality` · `results/serving`) |
| กติกากลาง G1–G12 · กติกาเฉพาะ R1–R4 ที่ค่าขอบทุกจุดใน [TEST-DATA.md](../docs/TEST-DATA.md) | ฟังก์ชัน `dayOf()` ระดับหน่วย (ไม่มีหน้าจอให้อัด GIF) · ระบุเป็นความเสี่ยงในข้อ 7 |
| Outbox · Dispatcher · ลองซ้ำ · เพดาน 429 · NGINX 2 upstream · API key ของ NGINX | การกรองกรอบด้วย `conf_threshold` (mock ตอบ `conf` 0.9 ทุกกรอบ) · ครอบคลุมโดย C2 ในโหมด GPU |

## 2. สภาพแวดล้อม

- `hw/app`: `cp .env.example .env` · `docker compose up -d --build` · `AI_MODE=mock` · `ENABLE_TEST_API=1` · `BUG_MODE=0` · `MOCK_DELAY_MS=200`
- เว็บ `http://127.0.0.1:3430` · NGINX `http://127.0.0.1:8080` · บัญชี `staff1` (U1) · `staff2` (U2) · `reviewer1` · `admin1`
- ชุดทดสอบ: Python Playwright (Chromium headless) ใน [`test/e2e/`](e2e/) · ไฟล์ภาพทดสอบสร้างตอนรันจากชื่อไฟล์ตาม TEST-DATA (mock อ่านจำนวนจากชื่อไฟล์)
- ทุก Test Case เริ่มด้วย `POST /api/test/reset` (ยกเว้นข้อที่ระบุว่า "ต่อจาก") · พักหรือเปิด Dispatcher ด้วย `POST /api/test/dispatcher`
- ทุก Test Case อัดวิดีโอแล้วแปลงเป็น `evidence/gif/TC-….gif` (10 fps · กว้าง 960 px · ≤ 20 วินาที · ≤ 3 MB) · ข้อที่ตรวจผ่าน API แสดงคำขอและผลบนหน้าผลตรวจของชุดทดสอบก่อนอัด

## 3. Test Case

ช่อง "วิธี" — UI: ทำผ่านหน้าเว็บ · API: เรียก API ตรงเพื่อสร้างสภาพ แล้วตรวจผลบนหน้าเว็บ · API-only: ตรวจที่ API/HTTP แล้วแสดงผลบนหน้าผลตรวจ

### 3.1 R1–R4 · G7 · mock (ผู้ใช้ `staff1` ส่งชุดละ 1 ไฟล์ผ่าน `/submit` แล้วรอ `result-row` เป็นสถานะสุดท้าย)

| รหัส | อ้างอิง | ข้อมูล | ผลที่คาด | วิธี |
|---|---|---|---|---|
| TC-R1-1 | BR-R1 · FR-02 · FR-08 · FR-09 | `a3_f3_s3.jpg` (T 9) | `ALERT` | UI |
| TC-R1-2 | BR-R1 | `a4_f3_s3.jpg` (T 10) | `WARN` | UI |
| TC-R1-3 | BR-R1 | `a5_f3_s3.jpg` (T 11) | `WARN` | UI |
| TC-R1-4 | BR-R1 | `a7_f6_s6.jpg` (T 19) | `WARN` | UI |
| TC-R1-5 | BR-R1 | `a8_f6_s6.jpg` (T 20) | `OK` | UI |
| TC-R1-6 | BR-R1 | `a9_f6_s6.jpg` (T 21) | `OK` | UI |
| TC-R2-1 | BR-R2 | `a12_f12_s0.jpg` (N 0) | `ALERT` | UI |
| TC-R3-1 | BR-R3 | `a12_f12_s1.jpg` (N 1) | `WARN` | UI |
| TC-R3-2 | BR-R3 | `a12_f12_s2.jpg` (N 2) | `WARN` | UI |
| TC-R3-3 | BR-R3 | `a12_f12_s3.jpg` (N 3) | `OK` | UI |
| TC-R3-4 | BR-R3 | `a12_f12_s4.jpg` (N 4) | `OK` | UI |
| TC-R4-1 | BR-R4 | `a0_f0_s0.jpg` (T 0) | `INVALID` | UI |
| TC-R4-2 | BR-R4 | `a1_f0_s0.jpg` (T 1) | `ALERT` | UI |
| TC-R4-3 | BR-R4 | `a1_f1_s0.jpg` (T 2) | `ALERT` | UI |
| TC-R4-4 | BR-R4 | `a20_f18_s6.jpg` (T 44) | `OK` | UI |
| TC-R4-5 | BR-R4 | `a20_f19_s6.jpg` (T 45) | `OK` | UI |
| TC-R4-6 | BR-R4 | `a20_f20_s6.jpg` (T 46) | `INVALID` | UI |
| TC-PRI-1 | BR-G7 | `a0_f0_s0_pri.jpg` (R4 · R2) | `INVALID` | UI |
| TC-PRI-2 | BR-G7 | `a30_f15_s1.jpg` (T 46 · N 1 · R4 · R3) | `INVALID` | UI |
| TC-PRI-3 | BR-G7 | `a3_f3_s3_pri.jpg` (R1 `ALERT`) | `ALERT` | UI |
| TC-PRI-4 | BR-G7 · *R-06* | `a3_f3_s2.jpg` (T 8 → R1 `ALERT` · N 2 → R3 `WARN`) | `ALERT` | UI |
| TC-MOCK-1 | FR-15 | `cooler.jpg` (ไม่ตรงรูปแบบ → ค่าตั้งต้น 8 · 8 · 8) | `OK` | UI |
| TC-MOCK-2 | FR-15 | `a9_f7_s5_a.jpg` (ข้อความต่อท้าย) | `OK` | UI |
| TC-MOCK-3 | FR-15 · BR-G2 | `a9_f7_s5.png` (PNG) | `OK` | UI |

### 3.2 G1 · G2 · G3 การรับชุด (`staff1` ผ่าน `/submit`)

| รหัส | อ้างอิง | ข้อมูล | ผลที่คาด | วิธี |
|---|---|---|---|---|
| TC-G1-1 | BR-G1 · FR-03 · FR-04 | ชุดปกติ 29 ไฟล์ | `submit-success` · 29 แถวใหม่ | UI |
| TC-G1-2 | BR-G1 · FR-04 | ชุดปกติ 30 ไฟล์ | รับ · 30 แถว · สถานะสุดท้ายครบภายใน 60 วินาที | UI |
| TC-G1-3 | BR-G1 · FR-03 | ชุดปกติ 31 ไฟล์ | `submit-error` · ไม่มีแถวใหม่ | UI |
| TC-G1-4 | BR-G1 | กดส่งโดยไม่เลือกไฟล์ | `submit-error` · ไม่มีแถวใหม่ | UI |
| TC-G1-5 | BR-G1 | ชุด 1 ไฟล์ `a8_f6_s6.jpg` | รับ · 1 แถว | UI |
| TC-G1-6 | BR-G1 · *R-01* | ชุดปกติ 2 ไฟล์ | รับ · 2 แถว | UI |
| TC-G2-1 | BR-G2 | JPG 5,242,879 ไบต์ | รับ | UI |
| TC-G2-2 | BR-G2 | JPG 5,242,880 ไบต์ | รับ | UI |
| TC-G2-3 | BR-G2 | JPG 5,242,881 ไบต์ + `a8_f6_s6.jpg` | ปฏิเสธทั้งชุด · ไม่มีแถวใหม่ | UI |
| TC-G2-4 | BR-G2 | `a8_f6_s6.gif` + JPG 1 ไฟล์ | ปฏิเสธทั้งชุด | UI |
| TC-G2-5 | BR-G2 | ไฟล์ข้อความชื่อ `fake_a8_f6_s6.jpg` | ปฏิเสธทั้งชุด (magic bytes) | UI |
| TC-G3-1 | BR-G3 | ด่วน 4 ไฟล์ | รับ · `data-urgent="true"` ทุกแถว | UI |
| TC-G3-2 | BR-G3 | ด่วน 5 ไฟล์ | รับ · `data-urgent="true"` ทุกแถว | UI |
| TC-G3-3 | BR-G3 | ด่วน 6 ไฟล์ | `submit-error` · ไม่มีแถวใหม่ | UI |

### 3.3 G4 ลำดับ 4 : 1 (พัก Dispatcher → ส่งตามลำดับ → เปิด → ตรวจ `data-seq` บน `/results` · ทุกข้อตรวจด้วยว่าในกลุ่มเดียวกันเรียงตามเวลารับ `u01…u10` · `n01…n10` · *R-02*)

| รหัส | อ้างอิง | ขั้นตอน | ผลที่คาด (เรียงตาม `data-seq`) | วิธี |
|---|---|---|---|---|
| TC-G4-1 | BR-G4 · FR-05 · FR-16 | ปกติ 10 → ด่วน 5 → ด่วน 5 | ด่วน 4 · ปกติ 1 · ด่วน 4 · ปกติ 1 · ด่วน 2 · ปกติ 8 | API + UI |
| TC-G4-2 | BR-G4 | ด่วน 5 → ด่วน 5 (ไม่มีปกติ) | ด่วน 10 ติดกัน | API + UI |
| TC-G4-3 | BR-G4 | ปกติ 3 → ด่วน 3 | ด่วน 3 · ปกติ 3 | API + UI |
| TC-G4-4 | BR-G4 | ปกติ 2 → ด่วน 5 → ด่วน 5 | ด่วน 4 · ปกติ 1 · ด่วน 4 · ปกติ 1 · ด่วน 2 | API + UI |

### 3.4 G5 ลองซ้ำ

| รหัส | อ้างอิง | ข้อมูล | ผลที่คาด | วิธี |
|---|---|---|---|---|
| TC-G5-1 | BR-G5 · FR-07 | `a8_f6_s6_fail2.jpg` (ล้ม 2 ครั้ง) | `OK` · `data-attempts="3"` | UI |
| TC-G5-2 | BR-G5 · FR-07 | `a8_f6_s6_poison.jpg` | `ERROR` · `data-attempts="3"` | UI |
| TC-G5-3 | BR-G5 | `a9_f6_s6.jpg` · `a3_f3_s3.jpg` ชุดเดียวกับ fail2 และ poison | `OK` · `ALERT` · `data-attempts="1"` | UI |
| TC-G5-4 | BR-G5 | ส่ง poison ซ้ำเป็นชุดใหม่ | รายการใหม่ `ERROR` · รายการเดิมไม่เปลี่ยน | UI |
| TC-G5-5 | BR-G5 · *R-03* | `MOCK_DELAY_MS=59000` · ส่ง 1 ไฟล์ | `OK` · `data-attempts="1"` | UI |
| TC-G5-6 | BR-G5 · *R-03* | `MOCK_DELAY_MS=60000` | `OK` · `data-attempts="1"` | UI |
| TC-G5-7 | BR-G5 · *R-03* | `MOCK_DELAY_MS=61000` | timeout ทุกครั้ง → `ERROR` · `data-attempts="3"` | UI |

### 3.5 G6 เพดาน 429 (พัก Dispatcher · สร้าง P ผ่าน API)

| รหัส | อ้างอิง | ขั้นตอน | ผลที่คาด | วิธี |
|---|---|---|---|---|
| TC-G6-1 | BR-G6 · FR-13 | ปกติ 30 × 6 + 19 (P = 199) | รับทุกชุด · `telemetry-pending` = 199 | API + UI |
| TC-G6-2 | BR-G6 | ต่อจาก G6-1 ส่งปกติ 1 (P + n = 200) | รับ · `telemetry-pending` = 200 | UI |
| TC-G6-3 | BR-G6 | ต่อจาก G6-2 ส่งปกติ 1 (P + n = 201) | HTTP 429 · `Retry-After: 60` · `submit-error` | UI |
| TC-G6-4 | BR-G6 | ต่อจาก G6-3 ส่งด่วน 5 | รับ | UI |
| TC-G6-5 | BR-G6 | P = 192 แล้วส่งปกติ 17 (P + n = 209) | 429 · `Retry-After: 120` | API-only |
| TC-G6-6 | BR-G6 · *R-04* | P = 192 แล้วส่งปกติ 16 (P + n = 208) | 429 · `Retry-After: 60` | API-only |

### 3.6 G8 การแก้ผล

| รหัส | อ้างอิง | ผู้ใช้ · เหตุผล | ผลที่คาด | วิธี |
|---|---|---|---|---|
| TC-G8-1 | BR-G8 · FR-10 | `reviewer1` · `นับผิดไปบ` (9) | `override-error` · สถานะไม่เปลี่ยน | UI |
| TC-G8-2 | BR-G8 · FR-10 · *R-07* | `reviewer1` · `นับผิดไปบ้` (10) | รับ · `data-status` ใหม่ · `data-original-status` เดิม · ประวัติ `GET /api/items/{id}/override` มีผู้แก้ `reviewer1` และเวลาที่แก้ | UI + API |
| TC-G8-3 | BR-G8 | `reviewer1` · `นับผิดไปบ้า` (11) | รับ | UI |
| TC-G8-4 | BR-G8 | `reviewer1` · `   นับผิด   ` (เหลือ 6) | ปฏิเสธ | UI |
| TC-G8-5 | BR-G8 · BR-G12 | `staff1` | ไม่มี `override-open` · API แก้ผล 403 | UI + API |
| TC-G8-6 | BR-G8 · BR-G12 | `admin1` | API แก้ผล 403 | API-only |

### 3.7 G9 · G10 · G11 รายงาน (`reviewer1` เปิด `/report` วันนี้)

| รหัส | อ้างอิง | ข้อมูลของ U1 | ผลที่คาด | วิธี |
|---|---|---|---|---|
| TC-G9-1 | BR-G9 · BR-G10 · FR-11 | OK 3 · WARN 2 | `60.0` · `data-alert="none"` | API + UI |
| TC-G9-2 | BR-G9 · BR-G10 | OK 82 · WARN 55 | `59.9` · `red` | API + UI |
| TC-G9-3 | BR-G9 · BR-G10 | OK 83 · WARN 55 | `60.1` · `none` | API + UI |
| TC-G9-4 | BR-G9 | OK 1 · WARN 15 | `6.3` (ปัดครึ่งขึ้น) · `red` | API + UI |
| TC-G9-5 | BR-G9 · BR-G10 | INVALID 2 · ERROR 1 | `NA` · `data-total` = 3 · `none` | API + UI |
| TC-G9-6 | BR-G9 | OK 3 · WARN 2 · INVALID 4 · ERROR 1 | `60.0` · `data-total` = 10 | API + UI |
| TC-G9-7 | BR-G9 · BR-G8 | ต่อจาก G9-1 แก้ OK 1 รายการเป็น WARN | `40.0` · `red` | UI |
| TC-G9-8 | BR-G9 | U2 ไม่ส่ง | แถว U2 `data-total` = 0 · `NA` | UI |
| TC-G9-9 | BR-G9 · BR-G10 · *R-08* | OK 3 · WARN 1 · ALERT 1 | `60.0` (ตัวหารรวม ALERT · ถ้าไม่รวมจะได้ 75.0) · `none` | API + UI |
| TC-G11-1 | BR-G11 · FR-12 | ต่อจาก G9-6 กด `report-export-csv` | หัว `date,unit,total,ok,warn,alert,invalid,error,ok_rate` · แถว U1 `<วันนี้>,U1,10,3,2,0,4,1,60.0` | UI |

### 3.8 G12 สิทธิ์ · การเข้าสู่ระบบ

| รหัส | อ้างอิง | ขั้นตอน | ผลที่คาด | วิธี |
|---|---|---|---|---|
| TC-G12-1 | BR-G12 · FR-09 | `staff1` ส่ง แล้ว `staff2` เปิด `/results` | ไม่เห็นแถว U1 | UI |
| TC-G12-2 | BR-G12 · FR-20 | `admin1` เปิด `/submit` · เรียก API ส่งชุด | พากลับ `/login` หรือ 403 | UI + API |
| TC-G12-3 | BR-G12 · FR-20 | `staff1` เปิด `/telemetry` · `/report` | พากลับ `/login` หรือ 403 | UI |
| TC-G12-4 | BR-G12 | `reviewer1` เปิด `/results` | เห็นทั้ง U1 และ U2 | UI |
| TC-G12-5 | FR-20 | ไม่ล็อกอิน เปิด `/results` | พากลับ `/login` | UI |
| TC-G12-6 | BR-G12 · FR-20 · *R-10* | `admin1` เปิด `/results` · `/report` · เรียก `/api/results` · `/api/report` | ถูกกันทุกทาง | UI + API |
| TC-AUTH-1 | FR-01 | ล็อกอิน 4 บัญชีทีละบัญชี | ไปหน้าแรกตามบทบาท · `current-user` ถูกต้อง · ออกจากระบบได้ | UI |
| TC-AUTH-2 | FR-01 · *R-15* | รหัสผ่านผิด | `login-error` · อยู่ที่ `/login` · ไม่มีคุกกี้ `cc_session` · `/api/auth/me` ตอบ `{"user":null}` | UI |

### 3.9 ระบบ · การเชื่อมต่อ

| รหัส | อ้างอิง | ขั้นตอน | ผลที่คาด | วิธี |
|---|---|---|---|---|
| TC-UP-1 | FR-06 · FR-13 · FR-15 · *R-13* | ส่ง 30 ไฟล์ | `upstream-row` 2 แถว `data-count` > 0 ทั้งคู่ · ผลรวม `data-count` = 30 (1 คำขอต่อภาพ) · `nginx_access.log` มี upstream 2 ที่อยู่ | UI |
| TC-UP-2 | FR-05 · FR-06 · FR-07 | `docker compose stop mock-ai-1` → รอ 10 วินาที → ส่ง 20 ไฟล์ | สถานะสุดท้ายครบ 20 ไม่มี `ERROR` · mock-ai-1 `down` | UI |
| TC-KEY-1 | FR-06 | `POST :8080/v1/predict` ไม่มี `Authorization` | 401 | API-only |
| TC-STAMP-1 | FR-14 | เปิดทุกหน้าที่บทบาทนั้นเข้าได้ | `build-stamp` มี `hw-1a-cy85i0` · `AI_MODE=mock` · commit สั้น 7 หลัก (ตรงกับ `data-commit`) · เวลา UTC | UI |
| TC-TEL-1 | FR-13 | `admin1` เปิด `/telemetry` ระหว่างพัก Dispatcher มีงานปกติ 7 | `telemetry-pending` = 7 · `upstream-row` 2 แถว | API + UI |
| TC-API-1 | FR-16 · *R-11* | เรียก `/api/test/reset` และ `/api/test/dispatcher` ไม่มี `X-Test-Key` และ key ผิด | ปฏิเสธ (401/403) ทุกครั้ง · ข้อมูลไม่ถูกลบ · Dispatcher ไม่ถูกพัก | API-only |
| TC-HEALTH-1 | FR-18 · *R-14* | `GET /api/health` | 200 · body `{"status":"ok"}` | API-only |
| TC-RES-1 | FR-09 | ส่ง OK 2 · WARN 1 · ALERT 1 แล้วเปิด `/results` | `results-summary` นับตรง · ทุกแถวมีจำนวน 3 ยี่ห้อและ `request_id` | UI |
| TC-RES-2 | FR-09 · *R-12* | ส่ง 300 ไฟล์ (10 ชุด) | `/results` แสดงครบ 300 แถวในหน้าเดียว ไม่มีการแบ่งหน้า | API + UI |
| TC-SEC-1 | NFR-06 · *R-18* | ค้นค่าของ API key เครื่องเช่าและ token ของ Vast.ai · Roboflow · Hugging Face ใน `git log --all -p` ทุก branch (รวม `evidence-live`) โดยไม่แสดงค่า | พบ 0 ครั้งทุกค่า | API-only |
| TC-DUP-1 | FR-02 · FR-04 · *F1* | เลือก 2 ไฟล์แล้วกด `submit-send` 3 ครั้งติดกัน | ได้ 1 ชุด · 2 แถว | UI |
| TC-UP-3 | FR-13 · *F4* | หยุด `mock-ai-0` และ `mock-ai-1` → ส่ง 1 ภาพ (`ERROR`) → เปิดคืน รอ 15 วินาที → ส่ง 6 ภาพ | `/telemetry` มี `upstream-row` 2 แถว เป็น `host:port` ทั้งคู่ `up` · ไม่มีแถวชื่อกลุ่ม | UI |

รวม **91 Test Case** (ข้อที่มี *R-xx* เพิ่มหรือแก้ตามผลตรวจไขว้ใน [PLAN-REVIEW.md](PLAN-REVIEW.md) · *F1* *F4* เพิ่มจากสิ่งที่พบใน [EXPLORATION.md](EXPLORATION.md)) (ขั้นต่ำของโจทย์ข้อ 9 ครบ 20 ข้อ: TC-R1-1…6 · TC-R2-1 · TC-R3-1…4 · TC-R4-1…6 · TC-PRI-1 · TC-PRI-2 · TC-MOCK-1)

## 4. Traceability

| Requirement | Test Case |
|---|---|
| FR-01 เข้าสู่ระบบ 4 บัญชี | TC-AUTH-1 · TC-AUTH-2 (รวมไม่มี session หลังล็อกอินผิด) |
| FR-02 หน้า `/submit` | TC-R1-1…TC-MOCK-3 · TC-G1-1…TC-G3-3 |
| FR-03 ตรวจชุดก่อนบันทึก | TC-G1-3 · TC-G1-4 · TC-G2-3…5 · TC-G3-3 · TC-G6-3 |
| FR-04 1 แถวต่อ 1 ภาพ | TC-G1-1 · TC-G1-2 · TC-G1-5 · TC-G1-6 · TC-DUP-1 |
| FR-05 Dispatcher ตาม G4 | TC-G4-1…4 · TC-UP-2 |
| FR-06 ส่ง NGINX พร้อม API key | TC-UP-1 · TC-UP-2 · TC-KEY-1 |
| FR-07 ลองซ้ำ | TC-G5-1…4 · TC-UP-2 |
| FR-08 นับจากกรอบ | TC-R1-1…6 · TC-MOCK-1…3 (การกรอง `conf_threshold` ตรวจใน C2 โหมด GPU) |
| FR-09 หน้า `/results` | TC-RES-1 · TC-RES-2 (300 แถว) · TC-G12-1 · TC-G12-4 · ทุกข้อใน 3.1 |
| FR-10 แก้ผล | TC-G8-1…4 · TC-G9-7 |
| FR-11 หน้า `/report` | TC-G9-1…8 |
| FR-12 CSV | TC-G11-1 |
| FR-13 `/telemetry` | TC-TEL-1 · TC-G6-1 · TC-G6-2 · TC-UP-1 · TC-UP-3 |
| FR-14 `build-stamp` | TC-STAMP-1 |
| FR-15 mock-ai | TC-MOCK-1…3 · TC-UP-1 |
| FR-16 API ทดสอบ | TC-API-1 (reset และ dispatcher) · TC-G4-1 |
| FR-17 `BUG_MODE=1` | ชุดทดสอบเดียวกันทั้งหมดรันกับ `BUG_MODE=1` · ผลที่คาด: ข้อค่าขอบของกติกาที่ผิดต้องไม่ผ่าน และ `BUG_MODE=0` ต้องผ่านครบ · ผลใน [BUG-HUNT.md](BUG-HUNT.md) (*R-17*) |
| FR-18 เปิดด้วย docker compose | TC-HEALTH-1 |
| FR-19 โมเดลบนเครื่องเช่า | นอกโหมดจำลอง: `results/deploy/E2E.md` · `evidence/gif/gpu-e2e.gif` |
| FR-20 ไม่มีสิทธิ์ → `/login` หรือ 403 | TC-G12-2 · TC-G12-3 · TC-G12-5 · TC-G12-6 |
| BR-G1 | TC-G1-1…6 |
| BR-G2 | TC-G2-1…5 · TC-MOCK-3 |
| BR-G3 | TC-G3-1…3 |
| BR-G4 | TC-G4-1…4 |
| BR-G5 | TC-G5-1…7 (รวมขอบเวลา 59 · 60 · 61 วินาที) |
| BR-G6 | TC-G6-1…6 |
| BR-G7 | TC-PRI-1…4 · TC-R4-1 |
| BR-G8 | TC-G8-1…6 · TC-G9-7 |
| BR-G9 | TC-G9-1…9 |
| BR-G10 | TC-G9-1…5 · TC-G9-7 |
| BR-G11 | TC-G11-1 |
| BR-G12 | TC-G12-1…4 · TC-G12-6 · TC-G8-5 · TC-G8-6 |
| BR-R1 | TC-R1-1…6 |
| BR-R2 | TC-R2-1 · TC-R4-2 · TC-R4-3 |
| BR-R3 | TC-R3-1…4 · TC-PRI-2 |
| BR-R4 | TC-R4-1…6 · TC-PRI-1 · TC-PRI-2 |
| NFR-05 GPU 2 ใบ · Failover (*R-16*) | นอกโหมดจำลอง: `results/serving/summary.json` (สัดส่วนต่อกลุ่ม GPU) · `results/serving/failover_timeline.json` (error ในช่วง `[40, 90)` = 0) · `evidence/gif/gpu-failover.gif` · ตรวจซ้ำได้ด้วย K8 · K10 · K11 |
| NFR-06 key ไม่อยู่ใน repository | TC-SEC-1 · TC-KEY-1 |
| NFR-11 upstream เป็น `127.0.0.1` (*R-19*) | นอกโหมดจำลอง: `results/serving/nginx_access.log` ทุกบรรทัด `$upstream_addr` = `127.0.0.1:8101–8104 · 8201–8204` (K8) · โหมดจำลองใช้ชื่อ container จึงไม่ใช้เกณฑ์นี้ |
| FR-14 instance id ในโหมด GPU (*R-20*) | นอกโหมดจำลอง: `evidence/gif/gpu-e2e.gif` · `results/deploy/E2E.md` |

## 5. Entry Criteria

- `GET /api/health` ตอบ 200 · ล็อกอินได้ทั้ง 4 บัญชี · `ENABLE_TEST_API=1` · `BUG_MODE=0`

## 6. Exit Criteria (ส่งมอบได้เมื่อครบทุกข้อ)

1. รัน Test Case ครบ **91 / 91 ข้อ (100%)** และทุกข้อมี GIF ใน `evidence/gif/`
2. ผ่าน **≥ 95%** ของทั้งหมด (≥ 87 ข้อ) และผ่าน **100%** ของ Test Case ขั้นต่ำ 20 ข้อของโจทย์ และของกติกา G1–G12 · R1–R4 ทุกข้อ
3. ข้อที่ไม่ผ่านจัดสาเหตุครบ **100%** (เว็บผิด / แผนผิด / สคริปต์ผิด) และไม่มีข้อ "เว็บผิด" ที่รุนแรงสูงค้างอยู่ (**0 ข้อ**)
4. TC-G1-2: สถานะสุดท้ายครบ 30 รายการภายใน **60 วินาที**

## 7. ความเสี่ยง

| ความเสี่ยง | ผลกระทบ | การรับมือ |
|---|---|---|
| ข้อมูลค้างจากข้อก่อนหน้าทำให้ `data-seq` หรือยอดรายงานเพี้ยน | ผลผิด | reset ก่อนทุกข้อ · ข้อ "ต่อจาก" รันเป็นกลุ่มตามลำดับ |
| ชุด G9-2/G9-3 มี 137–138 ภาพ ใช้เวลานาน | รันช้า | สร้างผ่าน API ชุดละ 30 · เปิด GIF เฉพาะส่วนหน้ารายงาน |
| `dayOf()` ที่เส้น 17:00 UTC ทดสอบผ่านหน้าเว็บไม่ได้ (ต้องเปลี่ยนเวลาระบบ) | G9 ส่วนวันไม่ครอบคลุม | ระบุเป็นช่องว่างของแผน |
| mock ตอบ `conf` 0.9 ทุกกรอบ | ไม่ทดสอบการกรอง | ครอบคลุมด้วย C2 (`eval_val.py` ผ่าน NGINX บน GPU) |
| P ที่มีทั้ง `QUEUED` และ `PROCESSING` พร้อมกัน (*R-05*) | G6 ทดสอบตอนพัก Dispatcher จึงมีแต่ `QUEUED` | การนับ P ใช้ query เดียวกันทั้ง 2 สถานะ (`state IN ('QUEUED','PROCESSING')`) · ยอมรับความเสี่ยง |
| เวลาข้ามวัน 16:59:59Z · 17:00:00Z · 17:00:01Z (*R-09*) | การจัดวันของรายงานไม่ได้ทดสอบผ่านหน้าเว็บ | ต้องเปลี่ยนเวลาของ container DB/เว็บ ซึ่งกระทบทุกข้อ · ยอมรับเป็นช่องว่างของแผน |
| TC-G5-5…7 รอ 1–4 นาทีต่อข้อ | รันช้า · GIF ถูกเร่งให้ไม่เกิน 20 วินาที | รันกลุ่มนี้ท้ายสุด · หลังจบตั้ง `MOCK_DELAY_MS=200` คืนเสมอ |
| upstream ล่มทั้งหมดแล้วกลับมา (F6) | ภายใน 10 วินาทีแรกหลังกลับมา NGINX ยังกันเครื่องที่ล้ม (`fail_timeout=10s`) และ Dispatcher ลองซ้ำ 3 ครั้งติดกันโดยไม่เว้นช่วง รายการช่วงนั้นจึงเป็น `ERROR` | บันทึกใน EXPLORATION.md · TC-UP-3 รอ 15 วินาที · ผู้ส่งงานส่งรายการ `ERROR` ใหม่ได้ (BR-G5) |
| TC-G5-6 ไม่นิ่ง | หน่วง 60 วินาทีชนเพดาน 60 วินาทีพอดี จึงผ่านหรือไม่ผ่านขึ้นกับเวลาเพียงไม่กี่มิลลิวินาที (พบใน BUG_MODE=1 รอบซ้ำ แล้วผ่านเมื่อรันใหม่) | รันซ้ำ 1 ครั้งก่อนจัดสาเหตุ · ใช้ TC-G5-5 (59 วินาที) และ TC-G5-7 (61 วินาที) เป็นหลักฐานหลักของขอบ |
