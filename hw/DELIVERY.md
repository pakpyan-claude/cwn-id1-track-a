# DELIVERY · CoolerCheck (`hw-1a-cy85i0`)

รายงานส่งมอบของแทร็ก A ข้อ 10 · ผู้สอบ ID 1 · repository `cwn-id1-track-a` · เขียนเมื่อ 2026-12-21

## 1. สรุปผู้บริหาร

| เรื่อง | ผล |
|---|---|
| ระบบ | เว็บ CoolerCheck (Next.js · Postgres · Dispatcher แบบ Outbox) ส่งภาพตู้แช่ไปนับขวดที่โมเดล YOLO บน GPU 2 ใบหลัง NGINX · มีโหมดจำลองสำหรับทดสอบ |
| ทดสอบในโหมดจำลอง | **ผ่าน 91 / 91 Test Case** พร้อม GIF ทุกข้อ · Exit Criteria ครบทั้ง 4 ข้อ |
| User Story ที่เป็น Must | 20 เรื่อง · ผ่าน 19 เรื่อง · อีก 1 เรื่อง (US-22 ความแม่นบนชุดวัดผลลับ) รอผลจากผู้สอน |
| คุณภาพโมเดล | Validation `status_agreement` **97.5** เทียบ Baseline 92.0 (+5.5 จุด) · เป้าหมายบนชุดวัดผลลับ ≥ 80.0 และดีกว่า Baseline ≥ 5.0 จุด |
| Serving | ความจุ c1 16 · c2 8 · **c3 64 ผู้ใช้พร้อมกัน** ภายใน SLO p95 ≤ 1,000 ms · error 0 ทุกขั้น · Failover error 0 |
| Bug Hunt | จับบั๊กที่ฝังด้วย `BUG_MODE=1` ได้ **3 / 3** |
| ค่าใช้จ่าย GPU | **$0.792** (RTX 3090 × 2 · 1.76 ชั่วโมง) |
| **ข้อสรุป** | **ส่งมอบได้** ตาม Exit Criteria ของ Test Plan · มีข้อจำกัดที่ต้องรู้ในหัวข้อ 6 |

## 2. ตาราง User Story → Requirement → Test Case → ผล

ผลของ Test Case มาจาก [`test/e2e/results.json`](test/e2e/results.json) (รอบที่บันทึก GIF · commit `3280585`) · Requirement จาก [`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md) หัวข้อ 4 · Test Case ของแต่ละ Requirement จาก [`test/TEST-PLAN.md`](test/TEST-PLAN.md) หัวข้อ 4 (เลือก Test Case ของ BR ก่อน เพราะทดสอบกติกาที่ค่าขอบ · เรื่องที่ไม่มี BR ใช้ Test Case ของ FR) · 3 เรื่องที่ทดสอบในโหมดจำลองไม่ได้ใช้หลักฐานจากเครื่องเช่า

| User Story | ลำดับ | Requirement | Test Case | ผล |
|---|---|---|---|---|
| US-01 อัปโหลดชุด 1–30 ภาพ | **Must** | FR-02 · FR-03 · FR-04 · BR-G1 · NFR-08 | TC-G1-1…6 · TC-DUP-1 | ✅ ผ่าน 7/7 |
| US-02 จำนวน 3 ยี่ห้อ | **Must** | FR-08 · FR-09 · FR-19 · NFR-03 | TC-R1-1…6 · TC-MOCK-1…3 · TC-RES-1…2 · TC-G12-1 · TC-G12-4 | ✅ ผ่าน 13/13 |
| US-03 สถานะจากยอดรวม | **Must** | FR-08 · BR-R1 | TC-R1-1…6 | ✅ ผ่าน 6/6 |
| US-04 ยี่ห้อหมด | **Must** | FR-08 · BR-R2 | TC-R2-1 · TC-R4-2…3 | ✅ ผ่าน 3/3 |
| US-05 ยี่ห้อใกล้หมด | **Must** | FR-08 · BR-R3 | TC-R3-1…4 · TC-PRI-2 | ✅ ผ่าน 5/5 |
| US-06 ภาพใช้ไม่ได้ | **Must** | FR-08 · BR-R4 | TC-R4-1…6 · TC-PRI-1…2 | ✅ ผ่าน 8/8 |
| US-07 ลำดับสถานะ | **Must** | FR-08 · BR-G7 | TC-PRI-1…4 · TC-R4-1 | ✅ ผ่าน 5/5 |
| US-08 ชุดด่วน | **Must** | FR-02 · FR-03 · BR-G3 | TC-G3-1…3 | ✅ ผ่าน 3/3 |
| US-09 ด่วน 4 : ปกติ 1 | **Must** | FR-05 · BR-G4 | TC-G4-1…4 | ✅ ผ่าน 4/4 |
| US-10 ชนิดและขนาดไฟล์ | **Must** | FR-03 · BR-G2 | TC-G2-1…5 · TC-MOCK-3 | ✅ ผ่าน 6/6 |
| US-11 ลองซ้ำ 3 ครั้ง | **Must** | FR-06 · FR-07 · FR-15 · BR-G5 | TC-G5-1…7 | ✅ ผ่าน 7/7 |
| US-12 แก้สถานะ | **Must** | FR-10 · BR-G8 · BR-G12 | TC-G8-1…6 · TC-G9-7 · TC-G12-1…4 · TC-G12-6 | ✅ ผ่าน 12/12 |
| US-13 รายงานรายวัน | **Must** | FR-11 · BR-G9 | TC-G9-1…9 | ✅ ผ่าน 9/9 |
| US-14 สีแดง < 60.0 | **Must** | FR-11 · BR-G10 | TC-G9-1…5 · TC-G9-7 | ✅ ผ่าน 6/6 |
| US-15 CSV | Should | FR-12 · BR-G11 | TC-G11-1 | ✅ ผ่าน 1/1 |
| US-16 เห็นเฉพาะเขตตัวเอง | **Must** | FR-09 · FR-20 · BR-G12 | TC-G12-1…4 · TC-G12-6 · TC-G8-5…6 | ✅ ผ่าน 7/7 |
| US-17 ไอทีดูมอนิเตอร์อย่างเดียว | **Must** | FR-13 · FR-20 · BR-G12 | TC-G12-1…4 · TC-G12-6 · TC-G8-5…6 · TC-TEL-1 | ✅ ผ่าน 8/8 |
| US-18 เพดาน 429 | **Must** | FR-03 · BR-G6 | TC-G6-1…6 | ✅ ผ่าน 6/6 |
| US-19 API key | **Must** | FR-06 · FR-19 · NFR-06 · NFR-11 | TC-UP-1…2 · TC-KEY-1 · TC-SEC-1 | ✅ ผ่าน 4/4 |
| US-20 2 GPU และ Failover | **Must** | FR-19 · NFR-05 | C1 · C4 (โหมด GPU): E2E ตอบจาก GPU 0 และ GPU 1 · Failover 8,085 คำขอ error 0 ทุกช่วง | ✅ ผ่าน |
| US-21 ตอบภายใน 1 วินาที | Should | FR-19 · NFR-01 · NFR-02 | C3 (โหมด GPU): c3 ผ่าน SLO p95 ≤ 1,000 ms และ error < 1% ถึง 64 ผู้ใช้พร้อมกัน (p95 901 ms · error 0) | ✅ ผ่าน |
| US-22 แม่นอย่างน้อย 80% | **Must** | FR-19 · NFR-03 · NFR-04 · NFR-10 | M3 · C2 (โหมด GPU): Validation 97.5 (Baseline 92.0) · เทรน 18.7 นาที 50 epoch · ชุดวัดผลลับ: ส่งครบ 200 รายการ error 0 · ผู้สอนเป็นผู้คำนวณผล | ⏳ รอผลชุดวัดผลลับ |
| US-23 ประวัติการแก้ | Should | FR-09 · FR-10 · BR-G8 | TC-G8-1…6 · TC-G9-7 | ✅ ผ่าน 7/7 |
| US-24 หน้ามอนิเตอร์ | Could | FR-13 · FR-14 | TC-TEL-1 · TC-G6-1…2 · TC-UP-1 · TC-UP-3 · TC-STAMP-1 | ✅ ผ่าน 6/6 |
| US-25 กรองตู้ `ALERT` | Could | FR-09 · NFR-09 | TC-RES-1…2 · TC-G12-1 · TC-G12-4 | ✅ ผ่าน 4/4 |

## 3. ผลทดสอบเทียบ Exit Criteria

| Exit Criteria ใน TEST-PLAN.md | ผล | ผ่าน |
|---|---|---|
| 1. รันครบ 91 / 91 และมี GIF ทุกข้อ | 91 / 91 · GIF 91 ไฟล์ · ใหญ่สุด 2.95 MB · รวมทุก GIF 70.4 MB (เพดาน 90 MB) | ✅ |
| 2. ผ่าน ≥ 95% · ผ่าน 100% ของขั้นต่ำ 20 ข้อและกติกา G1–G12 · R1–R4 | 100% | ✅ |
| 3. ข้อไม่ผ่านจัดสาเหตุครบ · ไม่มี "เว็บผิด" รุนแรงสูงค้าง | ข้อที่เคยไม่ผ่านระหว่างทางจัดสาเหตุครบใน TEST-REPORT · "เว็บผิด" ที่พบแก้แล้วทั้งหมด (reset deadlock · commit ใน build-stamp · F1 · F4) | ✅ |
| 4. TC-G1-2 ชุด 30 ภาพได้สถานะสุดท้ายภายใน 60 วินาที | 30 รายการได้สถานะสุดท้ายใน 1.6 วินาที | ✅ |

รายละเอียด: [`test/TEST-REPORT.md`](test/TEST-REPORT.md) · การตรวจไขว้ของ Test Plan โดย Codex: [`test/PLAN-REVIEW.md`](test/PLAN-REVIEW.md) · Bug Hunt: [`test/BUG-HUNT.md`](test/BUG-HUNT.md) · การสำรวจ: [`test/EXPLORATION.md`](test/EXPLORATION.md)

## 4. ผล Serving (GPU จริง)

| แบบ | การตั้งค่า | ความจุ | throughput ที่ความจุ |
|---|---|---:|---:|
| c1 | 1 process บน GPU 0 · `MAX_BATCH=1` | 16 | 28.3 req/s |
| c2 | 1 process บน GPU 0 · Micro-batching 32 | 8 | 25.8 req/s |
| c3 | 8 process บน 2 GPU · NGINX `least_conn` | **64** | 116.2 req/s |

- c2 ÷ c1 = 0.50 · c3 ÷ c2 = 8.00 · คอขวดคือ CPU ต่อ process (ถอดรหัสภาพ 1920 × 1080) ไม่ใช่ GPU: ตอน c1 อิ่มตัว GPU ใช้เพียง 15–16%
- Failover: หยุดกลุ่ม GPU 1 ระหว่างโหลด 32 ผู้ใช้ · 8,085 คำขอ error 0
- E2E: เว็บบนเครื่องเราส่ง 10 รายการแรกผ่าน NGINX บนเครื่องเช่า ได้สถานะครบ ตอบจากทั้ง 2 GPU

รายละเอียด: [`results/serving/SERVING.md`](results/serving/SERVING.md) · [`results/serving/summary.json`](results/serving/summary.json) · [`results/deploy/E2E.md`](results/deploy/E2E.md)

## 5. คุณภาพโมเดล

| | Baseline (epoch 3) | โมเดลที่เทรน (epoch 50) |
|---|---:|---:|
| Validation `status_agreement` | 92.0 | **97.5** |
| Validation `wape_total` | 9.9 | 3.3 |
| ชุดวัดผลลับ (200 ภาพ) | ส่งครบ · error 0 | ส่งครบ · error 0 |

ผลบนชุดวัดผลลับผู้สอนเป็นผู้คำนวณ · ตรวจภาพด้วยตาพบโมเดลตอบผิดเพราะกรอบซ้อนบนขวดเดียว (รายละเอียดใน [`results/train/COMPARE.md`](results/train/COMPARE.md))

## 6. สิ่งที่ยังไม่ผ่านและข้อจำกัด

| เรื่อง | ผลกระทบ | สถานะ |
|---|---|---|
| ความแม่นบนชุดวัดผลลับ (US-22 · NFR-03 · NFR-04) | ยังไม่ทราบผล · Validation 97.5 เกินเป้า 80.0 มาก | รอผลจากผู้สอน |
| กรอบซ้อนบนขวดเดียว | นับเกิน 1 ขวด · เปลี่ยนสถานะเมื่อจำนวนอยู่ที่ค่าขอบ (เช่น `6140fa27`) | เสนอเปิด `agnostic_nms` และตัดกรอบที่อยู่ในกรอบอื่น (เลือกค่าด้วย Validation) |
| F2 ออกจากระบบแล้ว token เดิมยังใช้ได้ 12 ชั่วโมง | กลาง · ถ้าคุกกี้รั่วจะใช้ต่อได้ · โจทย์ไม่ได้กำหนด | ยังไม่แก้ · บันทึกในความเสี่ยงของแผน |
| F6 upstream ล่มทุกตัวแล้วกลับมา | 10 วินาทีแรกหลังกลับมา รายการเป็น `ERROR` (ผู้ส่งงานส่งใหม่ได้ตาม G5) | ยังไม่แก้ · ทางแก้: เว้นช่วงระหว่างการลองซ้ำ |
| F3 เหตุผลการแก้ผลไม่มีความยาวสูงสุด · F5 NGINX ไม่รับ `bearer` ตัวพิมพ์เล็ก | ต่ำ | ยังไม่แก้ |
| TC-G5-6 (หน่วง 60 วินาทีพอดี) ไม่นิ่ง | ผ่านหรือไม่ขึ้นกับเวลาไม่กี่มิลลิวินาที | ใช้ TC-G5-5 / TC-G5-7 เป็นหลักฐานหลัก |
| Micro-batching (c2) ไม่ช่วย | ความจุ c2 ต่ำกว่า c1 เพราะงานติด CPU | ทางแก้: ถอดรหัสภาพแบบขนานก่อนเข้า batch |
| Overfitting เล็กน้อยหลัง epoch 25 | `val_loss` 3.338 → 3.415 | ครั้งต่อไปเทรน ~30 epoch หรือ early stopping |

## 7. ข้อสรุป

**ส่งมอบได้** · Exit Criteria ทั้ง 4 ข้อของ Test Plan ผ่าน (91 / 91 · ผ่าน 100% ของขั้นต่ำและกติกาทั้งหมด · ไม่มีเว็บผิดค้าง · ชุด 30 ภาพเสร็จภายใน 60 วินาที) และผลบน GPU จริงผ่าน SLO ที่ 64 ผู้ใช้พร้อมกันพร้อม Failover ที่ไม่มี error · สิ่งเดียวที่ยังไม่ทราบคือผลบนชุดวัดผลลับ ซึ่งผู้สอนเป็นผู้คำนวณ · ข้อจำกัดในหัวข้อ 6 ไม่ขัดกับ Exit Criteria แต่ควรแก้ F2 และ F6 ก่อนใช้งานจริง

weights `best.pt` และ `baseline.pt` แนบใน Release `hw-final` · ค่าใช้จ่ายใน [`results/cost.md`](results/cost.md) · พรอมต์ทุกขั้นใน [`PROMPTS.md`](PROMPTS.md)
