# ค่าใช้จ่าย · CoolerCheck (`hw-1a-cy85i0`)

ยอดรวมใช้แถวของ instance `67067587` ใน `vast_billing.csv` (Billing → Transaction History → Export All → Export CSV · export 2026-12-21 ราว 07:05 UTC หลังลบเครื่อง 1 ชั่วโมง)

| รายการ | ค่า |
|---|---|
| instance id | `67067587` (เครื่องเดียว เปิดขึ้นครั้งแรก ไม่มีเครื่องที่ลบทิ้งระหว่างทาง) |
| ป้ายเครื่อง | `hw-1a-cy85i0` · nonce `cy85i013nsye` |
| รุ่น GPU | 2 × NVIDIA GeForce RTX 3090 (24,576 MiB ต่อใบ) · Taiwan, TW · verified · reliability 0.997 |
| image | `pytorch/pytorch:2.7.1-cuda12.8-cudnn9-runtime` · disk 60 GB |
| ราคา GPU (`dph_base`) | $0.4320 / ชั่วโมง |
| ราคา disk 60 GB (`storage_total_cost`) | $0.0167 / ชั่วโมง ($0.20 / GB / เดือน) |
| ราคารวมต่อชั่วโมง (`dph_total`) | **$0.4487 / ชั่วโมง** |
| ราคารับส่งข้อมูล | $0.0013 / TB ทั้งขาเข้าและขาออก (`internet_down_cost_per_tb` · `internet_up_cost_per_tb`) |
| เวลาเริ่ม (UTC) | `2026-12-21T04:10:51Z` (`start_date` ใน `vast_instance_end.json`) |
| เวลาจบ (UTC) | `2026-12-21T05:57:12Z` (ลบเครื่อง · `instances_empty.txt` บันทึก `instances: 0` เวลา 05:57:36) |
| ระยะเวลาเช่า | 106.35 นาที = 1.7725 ชั่วโมง |

## สรุปค่าใช้จ่าย (ยอดเรียกเก็บจริงจาก `vast_billing.csv`)

| หมวด | แถวใน `vast_billing.csv` | ชั่วโมง × ราคา | USD |
|---|---|---|---:|
| ค่า GPU | `Instance 67067587 GPU charge` | 1.763 h × $0.4320 | $0.762 |
| ค่า disk | `Instance 67067587 storage charge` | 1.774 h × $0.0167 | $0.030 |
| ค่ารับส่งข้อมูล | ไม่มีแถว (ขาเข้า ≈ 1.2 GB · ขาออก ≈ 0.1 GB × $0.0013/TB) | — | $0.000 |
| **รวม** | | | **$0.792** |

เทียบกับการคำนวณเองจากเวลาเริ่ม–จบ (1.7725 h × $0.4487 = $0.7953): ต่างจากบิล $0.0033 (0.42%) เพราะ Vast.ai นับชั่วโมงเอง (GPU 1.763 h · disk 1.774 h) ไม่ใช่จากเวลาเริ่ม–จบในตารางด้านบน

เครดิตก่อนเช่า $3.00 → หลังลบเครื่อง $2.21 (ตรงกับยอด $0.79)

## เวลาแต่ละช่วง (จาก `heartbeat.jsonl` 522 บรรทัด · จบที่ `seq=521` · `phase=teardown` · `reason=exit`)

| ช่วง | เวลา UTC | นาที | ประมาณค่าเช่า ($0.4487/h) |
|---|---|---:|---:|
| เปิดเครื่อง + รอ image (ก่อน recorder) | 04:10:51 – 04:13:08 | 2.28 | $0.017 |
| `setup` | 04:13:08 – 04:17:56 | 4.79 | $0.036 |
| `train` (50 epoch · 1,123 วินาที + เลือก threshold) | 04:17:56 – 05:15:35 | 57.65 | $0.431 |
| `eval` | 05:15:35 – 05:21:44 | 6.15 | $0.046 |
| `serve` | 05:21:44 – 05:23:45 | 2.02 | $0.015 |
| `load` (c1 · c2 · c3) | 05:23:45 – 05:52:04 | 28.32 | $0.212 |
| `failover` | 05:52:04 – 05:54:48 | 2.73 | $0.020 |
| `teardown` | 05:54:48 – 05:56:23 | 1.59 | $0.012 |
| หลัง heartbeat สุดท้ายจนลบเครื่อง | 05:56:23 – 05:57:12 | 0.82 | $0.006 |
| **รวม** | 04:10:51 – 05:57:12 | **106.35** | **$0.795** |

หมายเหตุ: ช่วง `train` ยาวกว่าการเทรนจริง (18.7 นาที) เพราะรวมการเลือก threshold และเวลาที่ phase ค้างอยู่ระหว่างแก้สคริปต์ serve ก่อนเปลี่ยนเป็น `eval` · ยังไม่เกินเพดาน 60 นาที

## หลักฐาน (branch `evidence-live`)

- `evidence/live/vast_instance_start.json` · `vast_instance_end.json` (ลบ `extra_env` `jupyter_token` `onstart` แล้ว)
- `evidence/live/heartbeat.jsonl` · `timelapse/train.mp4` · `timelapse/eval.mp4`
- `evidence/live/instances_empty.txt` · `vast_backcheck.mp4` · `vast_billing.csv` (push ใน commit ปิดงานหลัง heartbeat สุดท้าย)
