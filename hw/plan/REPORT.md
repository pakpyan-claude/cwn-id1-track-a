# REPORT · coolercheck

**run:** `20261218-225208-kstw` · run dir `/workspace/.agent-team/20261218-225208-kstw`

| บล็อก | สกิล | บัญชีแผน | บัญชีจริง | นาทีแผน | นาทีจริง | calls | input | output | tokens* | สถานะ |
|---|---|---|---|---|---|---|---|---|---|---|
| B01 | cyolo | cyolo1 | cyolo1 | 7.5 | 1.317 | 1 | 201659 | 3520 | 27798 | ok |
| B02 | cyolo | cyolo1 | cyolo1 | 7.5 | 38.917 | 2 | 417610 | 3253 | 29119 | ok |
| B03 | review | yolo1+cyolo1 | cyolo1+yolo1 | 21.9 | 5.633 | 2 | 172481 | 36371 | 148626 | ok |
| B04 | cyolo | cyolo1 | cyolo1 | 18.8 | 1.183 | 1 | 187511 | 2822 | 22961 | ok |
| B05 | review | yolo1+cyolo1 | cyolo1+yolo2 | 21.9 | 9.017 | 2 | 209797 | 44749 | 180428 | ok |
| B06 | yolo | yolo1 | yolo1 | 29.5 | 8.333 | 1 | 70 | 42049 | 150408 | ok |
| B07 | yolo | yolo1 | yolo2 | 29.5 | 5.667 | 1 | 70 | 35274 | 127535 | ok |
| B08 | debate | yolo1+cyolo1+yolo2 | cyolo1+yolo1+yolo2 | 9.0 | 4.867 | 3 | 69039 | 36263 | 139785 | ok |
| B09 | cyolo | cyolo1 | cyolo1 | 18.7 | 1.183 | 1 | 135048 | 3295 | 22893 | ok |
| B10 | review | yolo1+cyolo1 | cyolo1+yolo1+yolo2 | 43.7 | 60.817 | 8 | 1090961 | 271817 | 1166836 | ok |
| B11 | cyolo | cyolo1 | cyolo1 | 18.7 | 2.667 | 1 | 300828 | 7974 | 39832 | ok |
| B12 | cyolo | cyolo1 | cyolo1 | 18.8 | 2.217 | 1 | 444961 | 6481 | 52015 | ok |
| B13 | cyolo | cyolo1 | cyolo1 | 7.5 | 2.600 | 1 | 231055 | 7603 | 33962 | ok |
| B14 | cyolo | cyolo1 | cyolo1 | 18.8 | 10.067 | 1 | 4446435 | 17030 | 100775 | ok |

\* tokens = input (ไม่รวม cache read) + cache_write + output ตามกติกา ledger ของ agent-team · รวม 2242973

สถานะ: ok=14

## ตัวปรับเวลา k (KC-QUEST ⑥ เรียนรู้)

| สกิล | จริง÷แผน | k ใหม่ | บล็อก |
|---|---|---|---|
| yolo | 0.237 | 0.588 | B06, B07 |
| cyolo | 0.517 | 0.269 | B01, B02, B04, B09, B11, B12, B13, B14 |
| review | 0.862 | 0.545 | B03, B05, B10 |
| debate | 0.541 | 0.541 | B08 |

บันทึกที่ `/workspace/plans/calib.json` · `plan` ครั้งถัดไปคูณเวลาด้วย k ของสกิล

## ภาพ

![Gantt จริง](gantt-actual.png)

![แผน vs จริง](compare.png)


## บล็อกที่คลาดจากแผนมากที่สุด

**B10 สคริปต์เทรน (review):** แผน 43.7 นาที · จริง 60.8 นาที (+17.1 นาที มากที่สุดในเชิงนาที) · 8 calls · 1.17 ล้านโทเคน (52% ของทั้ง run)

- **สาเหตุ 1 · เกณฑ์ done เขียนกำกวม:** รอบแรกเกณฑ์เขียนถึงไฟล์ผลการเทรน (`baseline.pt` · `train-log.csv`) ผู้ตรวจ Codex จึงขอผลเทรนจริงบน GPU ซึ่ง container ทำไม่ได้ → `bad_output` · ก่อน resume แก้ done เป็น "สคริปต์ `train.py` · `eval_val.py` · `common.py` ครบตามสเปก พิสูจน์ด้วย smoke test บน CPU กับข้อมูลสังเคราะห์ชุดเล็ก 2 epoch · การเทรนจริงอยู่ระยะ M" → APPROVED ในรอบ 2
- **สาเหตุ 2 · งานจริงใหญ่กว่าที่ประเมิน:** ต้องเขียนทั้งสคริปต์เทรน ตัววัด Validation และ smoke test ให้รันได้จริง ผู้ทำและผู้ตรวจจึงส่งไฟล์ยาวกลับไปมาหลายรอบ (output 272K)
- **บทเรียน:** เกณฑ์ done ของบล็อก review ต้องเป็นสิ่งที่ตรวจได้ใน container เท่านั้น · ประเมินเวลา review ต่อรอบ × จำนวนรอบที่อาจวน ไม่ใช่รอบเดียว

**B02 โลโก้:** แผน 7.5 นาที · จริง 38.9 นาที (5.2 เท่า มากที่สุดในเชิงสัดส่วน) · รอบแรกใช้สกิล `image` แต่บัญชี Codex นี้ไม่มีเครื่องมือสร้างภาพ → `bad_output` · เปลี่ยนเป็น `cyolo` ให้วาด PNG 256×256 ด้วย `web/public/make_logo.py` (Pillow) · เวลาจริงรวมช่วงรอระหว่างรอบแรกกับการ resume

**B14 รวมระบบ:** เวลาใกล้แผน แต่อ่าน input 4.45 ล้านโทเคน (ส่วนใหญ่เป็น cache read จากการอ่านโค้ดทั้ง repo) · ไม่นับในคอลัมน์ tokens ตามกติกา ledger

## สรุปการรัน 2 รอบ

| รอบ | คำสั่ง | ผล |
|---|---|---|
| 1 | `dagplan.py run coolercheck --detach` | ok 9 · bad_output 2 (B02 · B10) · blocked 3 (B07 · B13 · B14 รอบล็อกที่พัง) · ≈ 35 นาที |
| 2 | แก้ `blocks.json` (B02 · B10) → `dagplan.py export` → `team.py run graph.json --resume 20261218-225208-kstw` | ok 14/14 |

## ตรวจซ้ำบนเครื่องเรา (หลัง run)

นำ `app/` ออกมาจาก container แล้วสั่ง `docker compose up -d --build` บน Docker Desktop ของเครื่องเรา (ไฟล์ `.env` จาก `.env.example`)

- ครบ 5 service (web · db · nginx · mock-ai-0 · mock-ai-1) · `GET /api/health` → 200 `{"status":"ok"}`
- `web/scripts/api-smoke.mjs` → pass 73 fail 0
- `node --test web/lib/rules.test.mts` → pass 19 fail 0 (แก้ให้หา `hw/docs/TEST-DATA.md` เจอในโครงสร้างของ repo ด้วย · เดิมข้ามไป 1 ข้อ)
