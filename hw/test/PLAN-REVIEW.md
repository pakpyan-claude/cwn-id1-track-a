# Plan Review · ตรวจไขว้ Test Plan

| รายการ | ค่า |
|---|---|
| เอกสารที่ตรวจ | [TEST-PLAN.md](TEST-PLAN.md) รุ่น commit `76cfcea` (79 Test Case) |
| ผู้เขียนแผน | Claude Code desktop (บัญชี Claude ของผู้สอบ ไม่ใช่บัญชีใน `multi-account`) · CLI `claude` · รุ่น Opus 5.5 (ค่าย Anthropic) |
| **ผู้ตรวจ** | **บัญชี `cyolo1` · CLI `codex` 0.179.0 · รุ่น `gpt-6-luna` · effort `xhigh` (ค่าย OpenAI)** |
| เวลา | 2026-12-21 14:46:44 → 14:53:09 (+07:00) · 384 วินาที · ตรงกับบรรทัด `node: "D3"` ใน [`agent-team/ledger.jsonl`](../agent-team/ledger.jsonl) |
| วิธีเรียก | `docker exec multi-account python3 …/cyolo.py run "<prompt>" -a cyolo1 -d 4 --cwd /workspace/hw1a-review --json` |
| ไฟล์ที่ส่งให้ผู้ตรวจ | `TEST-PLAN.md` · `docs/REQUIREMENTS.md` · `docs/TEST-DATA.md` · `problems/10_coolercheck.md` (ไม่ส่ง `BUGS-SECRET.md`) |
| คำตอบดิบของผู้ตรวจ | [`evidence/plan-review/codex-cyolo1.md`](evidence/plan-review/codex-cyolo1.md) · prompt: [`evidence/plan-review/prompt.txt`](evidence/plan-review/prompt.txt) |
| ผล | 20 ข้อ: **สูง 8** · กลาง 12 · ต่ำ 0 → แก้ในแผนและชุดทดสอบ 17 ข้อ · อ้างหลักฐานระยะ GPU 3 ข้อ · รับเป็นความเสี่ยง 2 ข้อ |

## ข้อรุนแรงสูง (ทุกข้อมีผลการแก้)

| รหัส | ปัญหาที่ผู้ตรวจพบ | ตรวจซ้ำกับเอกสาร | การแก้ | ผลหลังแก้ |
|---|---|---|---|---|
| R-03 | BR-G5 มีขอบเวลา 59 · 60 · 61 วินาที แต่แผนทดสอบแค่ HTTP 500 | ✅ จริง: REQUIREMENTS BR-G5 "ตอบใน 59 วินาที → สำเร็จ · 60 → สำเร็จ · 61 → timeout" | เพิ่ม **TC-G5-5 · G5-6 · G5-7**: ตั้ง `MOCK_DELAY_MS` 59000 · 60000 · 61000 แล้วส่ง 1 ภาพ | ผ่าน: 59 s → `OK` attempts 1 · 60 s → `OK` attempts 1 · 61 s → `ERROR` attempts 3 (184 วินาที) |
| R-06 | TC-PRI-3 ไม่ได้ทดสอบ `ALERT > WARN` จริง (a3_f3_s3 ไม่เข้า R3) | ✅ จริง: N = 3 ไม่เข้า R3 | เพิ่ม **TC-PRI-4** `a3_f3_s2.jpg` (T 8 → R1 ALERT · N 2 → R3 WARN) คาด `ALERT` | ผ่าน |
| R-07 | BR-G8 ต้องเก็บผู้แก้และเวลา แต่ TC-G8-2 ตรวจแค่สถานะ | ✅ จริง: "เก็บสถานะเดิม ผู้แก้ และเวลา" | **TC-G8-2** ตรวจ `GET /api/items/{id}/override` เพิ่ม: `reviewer = reviewer1` · เวลาไม่เกิน 5 นาที · `OK → WARN` | ผ่าน (`reviewer1` · `2026-12-21T07:56:45Z`) |
| R-10 | ไม่มีกรณี admin เปิด `/results` · `/report` | ✅ จริง: BR-G12 ผู้ดูแลเข้าได้เฉพาะ `/telemetry` | เพิ่ม **TC-G12-6** ทั้งหน้าเว็บและ API | ผ่าน |
| R-11 | FR-16 ต้องตรวจ key ทั้ง reset และ dispatcher แต่แผนตรวจแค่ reset | ✅ จริง | **TC-API-1** ตรวจ dispatcher ไม่มี key และ key ผิด และยืนยันว่า Dispatcher ไม่ถูกพัก | ผ่าน |
| R-16 | NFR-05 สัดส่วน ≥ 20% ต่อกลุ่ม GPU และ error 0 ในช่วง Failover `[40, 90)` ไม่มี TC | ✅ จริง แต่เป็นข้อกำหนดของโหมด GPU (mock ไม่มีกลุ่ม GPU) | เพิ่มแถว **NFR-05** ใน Traceability อ้าง `results/serving/summary.json` · `failover_timeline.json` · `gpu-failover.gif` (ตรวจซ้ำด้วย K8 · K10 · K11) | ระยะ C วัดได้: Failover 8,085 คำขอ error 0 ทุกช่วง |
| R-18 | NFR-06 ต้องไม่มี key ใน repository ทุก branch แต่ไม่มี TC | ✅ จริง | เพิ่ม **TC-SEC-1**: ค้นค่าของ key เครื่องเช่า · `VAST_API_KEY` · `ROBOFLOW_API_KEY` · `HF_TOKEN` ใน `git log --all -p` (ไม่แสดงค่า) | ผ่าน: 4 ค่า · 33 commit · 4 ref (`main` · `evidence-live` · remote) · พบ 0 ครั้ง |
| R-19 | NFR-11 upstream ทุกตัวต้องเป็น `127.0.0.1` แต่ TC-UP-1 ไม่ตรวจ | ✅ จริง แต่เป็นข้อกำหนดของเครื่องเช่า (mock ใช้ชื่อ container) | เพิ่มแถว **NFR-11** ใน Traceability อ้าง `results/serving/nginx_access.log` (K8) | ระยะ C (นับจาก log 101,676 บรรทัด): คำขอ `/v1/predict` ทุกบรรทัดมี upstream เป็น `127.0.0.1:8101–8104 · 8201–8204` · มี 15 บรรทัดของ `GET /healthz` ที่ได้ 502 ตอนไม่มี upstream พร้อม ซึ่ง NGINX บันทึกเป็นชื่อกลุ่ม `coolercheck_ai` (ไม่ใช่ที่อยู่ภายนอก ไม่มีภาพถูกส่ง) |

## ข้อรุนแรงกลาง

| รหัส | ปัญหา | ตัดสิน | การแก้ |
|---|---|---|---|
| R-01 | BR-G1 ขาดกรณี 2 ภาพ | รับ | เพิ่ม **TC-G1-6** |
| R-02 | G4 ไม่ตรวจ FIFO ในกลุ่มเดียวกัน | รับ | TC-G4-1…4 ตรวจว่า `u01…` และ `n01…` เรียงตามเวลารับ |
| R-04 | ขาด `P + n = 208 → Retry-After 60` | รับ | เพิ่ม **TC-G6-6** |
| R-05 | P ที่มีทั้ง `QUEUED` และ `PROCESSING` | รับเป็นความเสี่ยง | การนับใช้ query เดียว `state IN ('QUEUED','PROCESSING')` · บันทึกในข้อ 7 ของแผน |
| R-08 | ข้อมูล G9 ไม่มี ALERT ในตัวหาร | รับ | เพิ่ม **TC-G9-9** (OK 3 · WARN 1 · ALERT 1 → 60.0 · ถ้าไม่รวม ALERT จะได้ 75.0) |
| R-09 | ไม่ตรวจการจัดวัน 16:59:59Z / 17:00:00Z | รับเป็นความเสี่ยง | ต้องเปลี่ยนเวลาระบบของ container · บันทึกในข้อ 7 |
| R-12 | ไม่ตรวจ 300 แถวในหน้าเดียว | รับ | เพิ่ม **TC-RES-2** |
| R-13 | ไม่ตรวจ 1 คำขอต่อภาพ | รับ | **TC-UP-1** ตรวจผลรวม `data-count` = 30 |
| R-14 | TC-HEALTH-1 ไม่ตรวจ body | รับ | ตรวจ `{"status":"ok"}` |
| R-15 | TC-AUTH-2 ไม่ตรวจว่าไม่มี session | รับ | ตรวจว่าไม่มีคุกกี้ `cc_session` และ `/api/auth/me` ตอบ `{"user":null}` |
| R-17 | FR-17 ไม่มีผลที่คาดในแผน | รับ | Traceability ระบุผลที่คาดของ `BUG_MODE=1` และอ้าง [BUG-HUNT.md](BUG-HUNT.md) |
| R-20 | FR-14 โหมด GPU ต้องมี instance id | รับ (โหมด GPU) | Traceability อ้าง `gpu-e2e.gif` · `results/deploy/E2E.md` |

## ผลต่อแผน

- Test Case 79 → **89** (ข้อที่เพิ่มหรือแก้มีป้าย *R-xx* ในแผน) · Exit criteria ปรับเป็น 89 / 89 และ ≥ 85 ข้อ
- ตรวจผลของผู้ตรวจก่อนแก้ทุกข้อโดยเทียบข้อความใน REQUIREMENTS / TEST-DATA · ไม่พบข้อที่ผู้ตรวจอ้างผิด
- ระหว่างรันข้อที่เพิ่ม พบ 2 ข้อเป็นความผิดของสคริปต์/แผนเอง (บันทึกใน [TEST-REPORT.md](TEST-REPORT.md)): TC-AUTH-2 คาด `/api/auth/me` 401 แต่ออกแบบให้ตอบ 200 `{"user":null}` · TC-RES-2 ส่ง 300 ภาพรวดเดียวจนชนเพดาน G6 (429 ถูกต้องตามกติกา) จึงแก้ให้รอแต่ละชุดเสร็จก่อน
