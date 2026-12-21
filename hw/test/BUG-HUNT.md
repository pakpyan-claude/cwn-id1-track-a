# Bug Hunt · `BUG_MODE=1`

ล่าบั๊กโดยไม่เปิด `docs/BUGS-SECRET.md` · ใช้ชุดทดสอบเดียวกับ [TEST-REPORT.md](TEST-REPORT.md) โดยไม่แก้ Test Case

| รายการ | ค่า |
|---|---|
| สภาพแวดล้อม | `hw/app/.env`: `AI_MODE=mock` · `BUG_MODE=1` · `ENABLE_TEST_API=1` · `MOCK_DELAY_MS=200` · `docker compose up -d web` |
| รอบที่ 1 (ไม่มี GIF) | `python test/e2e/run.py --no-gif --out test/evidence/bughunt/results-bugmode1.json` · 2026-12-21 ≈ 07:10 UTC · **ผ่าน 72 · ไม่ผ่าน 7** จาก 79 |
| รอบที่ 2 (อัด GIF เฉพาะข้อที่ไม่ผ่าน) | `python test/e2e/run.py TC-R1-5 TC-R4-5 TC-G5-1 TC-G6-2 TC-G6-3 TC-G6-4 TC-RES-1 --gif-dir test/evidence/bughunt/gif …` · ไม่ผ่านซ้ำครบ 7 ข้อ |
| เทียบ `BUG_MODE=0` | 79 / 79 ผ่าน ([TEST-REPORT.md](TEST-REPORT.md)) · ข้อที่ไม่ผ่านจึงมาจาก `BUG_MODE=1` เท่านั้น |
| หลักฐาน | [`evidence/bughunt/results-bugmode1.json`](evidence/bughunt/results-bugmode1.json) · [`evidence/bughunt/gif/`](evidence/bughunt/gif/) |

## ผล: จับได้ **3 / 3** บั๊ก

| # | กติกา | Test Case ที่จับได้ | ผลที่คาด | ผลที่ได้ | ข้อสรุป | GIF |
|---|---|---|---|---|---|---|
| B1 | BR-R1 (ค่าขอบบน T = 20) | **TC-R1-5** `a8_f6_s6.jpg` | `OK` | `WARN` | ค่าขอบ T = 20 ถูกจัดเป็น `WARN` (น่าจะเทียบ `T ≤ 20` แทน `T < 20`) · TC-R1-4 (T 19 → `WARN`) และ TC-R1-6 (T 21 → `OK`) ยังผ่าน จึงผิดที่จุดเดียว | [TC-R1-5](evidence/bughunt/gif/TC-R1-5.gif) |
| B2 | BR-R4 (ค่าขอบบน T = 45) | **TC-R4-5** `a20_f19_s6.jpg` | `OK` | `INVALID` | T = 45 ถูกตัดเป็นภาพผิดปกติ (น่าจะเทียบ `T ≥ 45` แทน `T > 45`) · TC-R4-4 (T 44) และ TC-R4-6 (T 46) ยังถูก | [TC-R4-5](evidence/bughunt/gif/TC-R4-5.gif) |
| B3 | BR-G6 (เพดาน P + n = 200) | **TC-G6-2** P 199 + n 1 | รับ | HTTP 429 · `Retry-After: 60` | ระบบปฏิเสธเมื่อ P + n = 200 (น่าจะเทียบ `≥ 200` แทน `> 200`) | [TC-G6-2](evidence/bughunt/gif/TC-G6-2.gif) |

## ข้อที่ไม่ผ่านเพราะผลพ่วง (ไม่ใช่บั๊กใหม่)

| Test Case | อาการ | สาเหตุ | จัดเป็น |
|---|---|---|---|
| TC-G5-1 | `fail2` ได้ `WARN` (attempts 3 ถูกต้อง) | ไฟล์ทดสอบ `a8_f6_s6_fail2.jpg` มี T = 20 ตรงกับ B1 · การลองซ้ำของ G5 ทำงานถูก | เว็บผิด (B1) · ปรับแผน: ใช้ `a9_f6_s6_fail2.jpg` (T 21) เพื่อแยกการทดสอบ G5 ออกจาก R1 |
| TC-RES-1 | นับได้ OK 1 · WARN 2 (คาด OK 2 · WARN 1) | มี `a8_f6_s6.jpg` (T 20) ในชุด | เว็บผิด (B1) |
| TC-G6-3 · TC-G6-4 | ล้มตอนเตรียมข้อมูล: เติมคิวถึง 200 ไม่ได้ (429 ที่ P 180 + n 20) | B3 ปฏิเสธชุดที่ทำให้ P + n = 200 | เว็บผิด (B3) · ข้อนี้จึงยังไม่ได้ตรวจ 201 / ด่วนที่เพดาน ในโหมดบั๊ก |

## สิ่งที่ได้เรียนรู้

- Test Case ค่าขอบแบบ 3 จุด (ต่ำกว่า · เท่ากับ · สูงกว่า) จับบั๊กได้ครบทั้ง 3 ข้อ และชี้ตำแหน่งได้ทันทีเพราะจุดข้างเคียงยังผ่าน
- ข้อมูลทดสอบที่ตรงค่าขอบของกติกาอื่นโดยบังเอิญ (T = 20 ในไฟล์ `fail2`) ทำให้ข้อหนึ่งไม่ผ่านเพราะอีกกติกา · ข้อมูลของ Test Case ที่ทดสอบกติกา X ควรอยู่ห่างจากค่าขอบของกติกาอื่น
