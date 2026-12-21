# Exploratory Charters · CoolerCheck

รูปแบบ: *Explore* <เป้าหมาย> *with* <เครื่องมือ/ข้อมูล> *to discover* <ข้อมูลที่ต้องการ> · ครั้งละ 20–30 นาที · บันทึกผลใน [EXPLORATION.md](EXPLORATION.md)
สภาพแวดล้อม: `AI_MODE=mock` · `BUG_MODE=0` · `http://127.0.0.1:3430`

| # | Charter | เหตุผลที่เลือก | ข้อมูล/เครื่องมือ |
|---|---|---|---|
| CH-1 | Explore **การรับชุดภาพที่ `/submit`** with ไฟล์ที่ขอบ 5 MB · ไฟล์ปลอมนามสกุล · ชุด 0/30/31 ไฟล์ · ช่องด่วน · การกดส่งซ้ำเร็ว ๆ to discover ว่าชุดที่ผิดถูกปฏิเสธทั้งชุดจริง และไม่มีแถวค้างครึ่งชุด | G1–G3 คือด่านแรกของข้อมูลทุกชิ้น ถ้ารั่วจะกระทบรายงานทั้งหมด | ไฟล์ทดสอบจาก `test/e2e/lib.py` · DevTools Network |
| CH-2 | Explore **คิวและ Dispatcher** with API พัก/เปิด Dispatcher · ชุดปกติและด่วนสลับกัน · ไฟล์ `fail2`/`poison` to discover ลำดับ 4 : 1 ข้ามชุด การลองซ้ำ 3 ครั้ง และเพดาน 429 กับ `Retry-After` | ลำดับและการลองซ้ำมองไม่เห็นจากหน้าเว็บโดยตรง ต้องอ่านจาก `data-seq` · `data-attempts` | `/api/test/dispatcher` · `/results` · `/telemetry` |
| CH-3 | Explore **การแก้ผลและรายงาน** with บัญชี reviewer · เหตุผลภาษาไทยมีวรรณยุกต์และช่องว่างหัวท้าย · รายงาน · CSV to discover การนับความยาวเป็น code point การเก็บสถานะเดิม และ `ok_rate` หลังแก้ผลกับไฟล์ CSV ที่ตรงกับหน้าจอ | G8–G11 มีค่าขอบเชิงตัวเลข (10 ตัวอักษร · 60.0 · ปัดครึ่งขึ้น) ที่ผิดง่าย | `reviewer1` · `/report` · `report-export-csv` |
| CH-4 | Explore **สิทธิ์ตามบทบาท** with 4 บัญชี · เปิด URL ตรง · เรียก API ด้วยคุกกี้ของบทบาทที่ไม่มีสิทธิ์ · ไม่ล็อกอิน to discover หน้าหรือ API ที่ลืมตรวจสิทธิ์ (G12 · FR-20) | การรั่วของสิทธิ์ไม่แสดงอาการในเส้นทางปกติ | `staff1` · `staff2` · `reviewer1` · `admin1` · DevTools |
| CH-5 | Explore **ความทนทานของ upstream** with `docker compose stop mock-ai-1` ระหว่างมีงาน · NGINX ไม่มี API key to discover ว่างานไม่หาย ไม่ ERROR และหน้า `/telemetry` บอกสถานะจริง | ระบบจริงมี GPU 2 กลุ่ม ต้องรับมือเมื่อกลุ่มหนึ่งล่ม | docker compose · `/telemetry` · `logs/nginx_access.log` |
