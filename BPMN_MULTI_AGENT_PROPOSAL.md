# แนวทางสร้าง Multi-Agent สำหรับ Generate BPMN Flow

เอกสารนี้สรุปวิธีออกแบบระบบ Multi-Agent สำหรับรับ requirement ภาษาคน แล้วสร้าง BPMN 2.0 XML ที่ตรวจสอบได้และพร้อมใช้งาน

## 1) เป้าหมาย

- รับโจทย์กระบวนการธุรกิจจากผู้ใช้
- แปลงเป็น BPMN flow แบบมีโครงสร้าง
- ตรวจสอบความถูกต้องของ BPMN ก่อนส่งผลลัพธ์
- ลดงานแก้มือด้วยรอบการตรวจและแก้ไขอัตโนมัติ

## 2) สถาปัตยกรรมที่แนะนำ

ใช้ 4 บทบาทหลักภายใต้ Supervisor

1. Process Analyst Agent
   - วิเคราะห์ requirement และสกัดข้อมูลเชิงกระบวนการ
   - คืนค่าเป็นสเปกกลาง เช่น actors, steps, decisions, exceptions
2. BPMN Designer Agent
   - แปลงสเปกกลางเป็น BPMN 2.0 XML
   - รักษาโครงสร้าง process ให้ครบ start/end/gateway/sequence flow
3. BPMN Validator Agent
   - ตรวจ XML syntax และกฎ BPMN พื้นฐาน
   - คืนค่า error แบบ machine-readable
4. Critic/Refiner Agent
   - นำ error ไปแก้ XML แบบเฉพาะจุด
   - ลดการแก้ไขที่กระทบส่วนที่ถูกต้อง

## 3) Workflow การทำงาน

1. ผู้ใช้ส่ง requirement
2. Supervisor เรียก Process Analyst
3. Supervisor ส่งสเปกให้ BPMN Designer สร้าง XML
4. Supervisor เรียก BPMN Validator ตรวจผล
5. ถ้าไม่ผ่าน ให้เรียก Critic/Refiner แล้ววนตรวจซ้ำ
6. ถ้าผ่าน ให้ส่ง BPMN XML + assumptions + warnings

## 4) สัญญาข้อมูล (Output Contract)

กำหนดให้แต่ละ agent ส่งผลลัพธ์ในรูปแบบที่อ่านต่อได้ง่าย

### 4.1 Analyst Output

```json
{
  "process_name": "Order to Cash",
  "actors": ["Customer", "Sales", "Warehouse"],
  "steps": [
    {"id": "S1", "name": "Receive order"},
    {"id": "S2", "name": "Check stock"}
  ],
  "decisions": [
    {"id": "D1", "question": "Stock available?", "yes": "S3", "no": "S4"}
  ],
  "exceptions": ["Payment timeout"],
  "assumptions": ["Single warehouse"]
}
```

### 4.2 Designer Output

```json
{
  "process_name": "Order to Cash",
  "bpmn_xml": "<definitions ...>...</definitions>",
  "warnings": [],
  "assumptions": ["Gateway uses exclusive split"]
}
```

### 4.3 Validator Output

```json
{
  "is_valid": false,
  "errors": [
    {
      "code": "MISSING_END_EVENT",
      "message": "Process must contain at least one endEvent",
      "location": "process:Order to Cash"
    }
  ]
}
```

## 5) Validation Rules ขั้นต้น

อย่างน้อยควรมี rule เหล่านี้

- XML ต้อง parse ได้
- มี startEvent อย่างน้อย 1
- มี endEvent อย่างน้อย 1
- sequenceFlow ทุกเส้นต้องมี sourceRef และ targetRef
- node ที่ถูกอ้างอิงใน flow ต้องมีอยู่จริง
- gateway ไม่ควรเป็นจุดตัน (มีแต่ขาเข้าหรือมีแต่ขาออก)

## 6) Prompt แนวทาง (ย่อ)

### Analyst Prompt

- สกัด flow ให้เป็นขั้นตอนที่ชัดเจน ไม่คลุมเครือ
- ระบุ unknown ที่ยังขาดข้อมูล
- ส่งออกเฉพาะ JSON ตาม schema

### Designer Prompt

- รับสเปก JSON แล้วสร้าง BPMN 2.0 XML
- ห้ามเขียนคำอธิบายยาว ให้ส่งตาม output contract เท่านั้น
- ต้องมี startEvent และ endEvent

### Validator Prompt

- ตรวจทั้ง syntax และกฎโครงสร้าง
- ส่งผลเป็น JSON: is_valid, errors
- errors ต้องมี code/message/location

### Refiner Prompt

- แก้ไขเฉพาะจุดที่ error แจ้ง
- หลีกเลี่ยงการเขียนใหม่ทั้งไฟล์
- ส่ง output รูปแบบเดียวกับ Designer

## 7) การแมปกับโค้ดปัจจุบัน

โปรเจกต์นี้มี Supervisor + Sub-agent อยู่แล้ว สามารถต่อยอดได้ทันที

- เพิ่ม sub-agent ใน src/sub_agents.py
  - analyst
  - bpmn_designer
  - bpmn_validator
  - bpmn_refiner (หรือใช้ critic เดิมแล้วปรับ prompt)
- เพิ่ม tool ใน src/main.py ให้ supervisor เรียกแต่ละบทบาท
- ปรับ system prompt ของ supervisor ให้ทำงานเป็น pipeline พร้อม retry สูงสุด เช่น 3 รอบ

## 8) เกณฑ์ความพร้อมใช้งานจริง

- ผลลัพธ์ BPMN parse ได้ทุกครั้ง
- validation ผ่านเกิน 90% จาก test prompts ที่เตรียมไว้
- เมื่อไม่ผ่าน ต้องมี error report ที่แก้ตามได้จริง
- มี golden test cases อย่างน้อย 10 เคส (simple/decision/exception)

## 9) ตัวอย่างคำสั่งใช้งาน

```bash
python src/main.py "ออกแบบกระบวนการอนุมัติใบลา มีหัวหน้างานและ HR และมีกรณีเอกสารไม่ครบ"
```

ผลลัพธ์ที่คาดหวัง

- BPMN XML
- assumptions ที่ระบบใช้ตีความ
- warnings หรือจุดที่ควรถามข้อมูลเพิ่ม

## 10) ขั้นตอนถัดไปที่แนะนำ

1. เพิ่ม schema กลางของ process spec ในโค้ด
2. เพิ่ม validator rule-based ใน Python ก่อน (ไม่ต้องรอ model)
3. ค่อยขยายเป็น hybrid validation (rule + LLM critic)
4. เพิ่ม test set สำหรับประเมินคุณภาพอย่างต่อเนื่อง
