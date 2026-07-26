# BPMN Prompt Test Cases

Use these prompts to test BPMN generation across different domains. Each case should
produce a `.bpmn` file with `bpmn:definitions`, `bpmn:collaboration`, `bpmn:participant`,
`bpmn:laneSet`, lanes, sequence flows, and BPMN DI layout.

## Recommended Command Pattern

Agent-first with no template fallback:

```bash
python src/main.py "<PROMPT>" --provider nvidia-nim --bpmn-complexity advanced --bpmn-fallback never --quiet --save-bpmn outputs/<name>.bpmn --debug-output outputs/<name>-debug.txt
```

Agent-first with valid fallback enabled:

```bash
python src/main.py "<PROMPT>" --provider nvidia-nim --bpmn-complexity advanced --bpmn-fallback auto --quiet --save-bpmn outputs/<name>.bpmn --debug-output outputs/<name>-debug.txt
```

Smaller diagram:

```bash
python src/main.py "<PROMPT>" --provider nvidia-nim --bpmn-complexity standard --bpmn-fallback auto --quiet --save-bpmn outputs/<name>.bpmn
```

## Expected File Checks

After generation, inspect the output file for:

```bash
rg -n "bpmn:definitions|bpmn:collaboration|bpmn:participant|bpmn:laneSet|bpmndi:BPMNDiagram|bpmndi:BPMNShape|bpmndi:BPMNEdge" outputs/<name>.bpmn
```

XML parse check:

```bash
python -c "import xml.etree.ElementTree as ET; ET.parse('outputs/<name>.bpmn'); print('xml-ok')"
```

## Test Cases

### 1. Procurement

```text
ออกแบบ BPMN swimlane สำหรับกระบวนการจัดซื้อสินค้าในองค์กร มีผู้ขอซื้อ หัวหน้าแผนก ฝ่ายจัดซื้อ ฝ่ายการเงิน และผู้ขาย ครอบคลุมการตรวจงบประมาณ การขอใบเสนอราคา การอนุมัติคำสั่งซื้อ กรณีงบไม่พอ กรณีผู้ขายส่งของล่าช้า และการ escalate เมื่ออนุมัติเกิน SLA
```

Suggested output:

```bash
outputs/procurement.bpmn
```

### 2. Customer Complaint Handling

```text
ออกแบบ BPMN swimlane สำหรับกระบวนการจัดการข้อร้องเรียนลูกค้า มีลูกค้า Call Center ทีมบริการหลังการขาย หัวหน้าทีม และฝ่ายกฎหมาย ครอบคลุมการรับเรื่อง การจัดลำดับความรุนแรง การตรวจสอบหลักฐาน การเสนอวิธีชดเชย กรณีข้อมูลไม่ครบ กรณีลูกค้าไม่ยอมรับข้อเสนอ และการ escalate ไปฝ่ายกฎหมาย
```

Suggested output:

```bash
outputs/customer-complaint.bpmn
```

### 3. Employee Onboarding

```text
ออกแบบ BPMN swimlane สำหรับกระบวนการ onboarding พนักงานใหม่ มีผู้สมัคร HR ผู้จัดการฝ่าย IT และฝ่ายบัญชี ครอบคลุมการยืนยันเอกสาร การเตรียมอุปกรณ์ การสร้างบัญชีผู้ใช้ การนัด orientation กรณีเอกสารไม่ครบ กรณีอุปกรณ์ไม่พร้อม และการแจ้งเตือนหากเริ่มงานภายใน 3 วันแล้วยังไม่พร้อม
```

Suggested output:

```bash
outputs/employee-onboarding.bpmn
```

### 4. Invoice Approval

```text
ออกแบบ BPMN swimlane สำหรับกระบวนการอนุมัติ invoice มีผู้ขาย ฝ่ายบัญชี เจ้าของงบประมาณ ผู้อนุมัติ และระบบ ERP ครอบคลุมการรับ invoice การจับคู่ PO การตรวจรับสินค้า การอนุมัติจ่ายเงิน กรณี invoice ไม่ตรง PO กรณีไม่มีใบตรวจรับ และการ escalate เมื่อ invoice ค้างเกิน SLA
```

Suggested output:

```bash
outputs/invoice-approval.bpmn
```

### 5. Incident Management

```text
ออกแบบ BPMN swimlane สำหรับกระบวนการจัดการ incident ของระบบ IT มีผู้แจ้งเหตุ Service Desk ทีม Infrastructure ทีม Application Incident Manager และผู้บริหาร ครอบคลุมการเปิด ticket การประเมิน severity การแก้ไขเบื้องต้น การสื่อสารสถานะ กรณี critical incident กรณีแก้ไม่ได้ภายใน SLA และ post-incident review
```

Suggested output:

```bash
outputs/incident-management.bpmn
```

### 6. Loan Application

```text
ออกแบบ BPMN swimlane สำหรับกระบวนการสมัครสินเชื่อ มีลูกค้า เจ้าหน้าที่สินเชื่อ ระบบเครดิตบูโร ผู้จัดการสาขา และฝ่ายปฏิบัติการ ครอบคลุมการรับคำขอ การตรวจเอกสาร การตรวจเครดิต การประเมินวงเงิน การอนุมัติหรือปฏิเสธ กรณีเอกสารไม่ครบ กรณีเครดิตไม่ผ่าน และการ escalate หากวงเงินเกินอำนาจอนุมัติ
```

Suggested output:

```bash
outputs/loan-application.bpmn
```

### 7. E-Commerce Return

```text
ออกแบบ BPMN swimlane สำหรับกระบวนการคืนสินค้า e-commerce มีลูกค้า ระบบร้านค้า คลังสินค้า ทีมตรวจสอบคุณภาพ ฝ่ายการเงิน และขนส่ง ครอบคลุมการขอคืนสินค้า การตรวจเงื่อนไข การรับสินค้าคืน การตรวจคุณภาพ การคืนเงิน กรณีเลยกำหนดคืน กรณีสินค้าเสียหายจากลูกค้า และการ escalate เมื่อคืนเงินล่าช้า
```

Suggested output:

```bash
outputs/ecommerce-return.bpmn
```

### 8. Change Request Approval

```text
ออกแบบ BPMN swimlane สำหรับกระบวนการอนุมัติ change request ในโครงการซอฟต์แวร์ มีผู้ร้องขอ Product Owner Tech Lead QA Project Manager และ CAB ครอบคลุมการรับคำขอ การวิเคราะห์ impact การประเมิน effort การอนุมัติ การวางแผน release กรณี impact สูง กรณีข้อมูลไม่ครบ และการ escalate ไป CAB
```

Suggested output:

```bash
outputs/change-request.bpmn
```

## Batch Smoke Test

Run a quick smoke test with auto fallback:

```bash
mkdir -p outputs
python src/main.py "ออกแบบ BPMN swimlane สำหรับกระบวนการจัดซื้อสินค้าในองค์กร มีผู้ขอซื้อ หัวหน้าแผนก ฝ่ายจัดซื้อ ฝ่ายการเงิน และผู้ขาย ครอบคลุมการตรวจงบประมาณ การขอใบเสนอราคา การอนุมัติคำสั่งซื้อ กรณีงบไม่พอ กรณีผู้ขายส่งของล่าช้า และการ escalate เมื่ออนุมัติเกิน SLA" --provider nvidia-nim --bpmn-complexity advanced --bpmn-fallback auto --quiet --save-bpmn outputs/procurement.bpmn
python src/main.py "ออกแบบ BPMN swimlane สำหรับกระบวนการจัดการข้อร้องเรียนลูกค้า มีลูกค้า Call Center ทีมบริการหลังการขาย หัวหน้าทีม และฝ่ายกฎหมาย ครอบคลุมการรับเรื่อง การจัดลำดับความรุนแรง การตรวจสอบหลักฐาน การเสนอวิธีชดเชย กรณีข้อมูลไม่ครบ กรณีลูกค้าไม่ยอมรับข้อเสนอ และการ escalate ไปฝ่ายกฎหมาย" --provider nvidia-nim --bpmn-complexity advanced --bpmn-fallback auto --quiet --save-bpmn outputs/customer-complaint.bpmn
python src/main.py "ออกแบบ BPMN swimlane สำหรับกระบวนการ onboarding พนักงานใหม่ มีผู้สมัคร HR ผู้จัดการฝ่าย IT และฝ่ายบัญชี ครอบคลุมการยืนยันเอกสาร การเตรียมอุปกรณ์ การสร้างบัญชีผู้ใช้ การนัด orientation กรณีเอกสารไม่ครบ กรณีอุปกรณ์ไม่พร้อม และการแจ้งเตือนหากเริ่มงานภายใน 3 วันแล้วยังไม่พร้อม" --provider nvidia-nim --bpmn-complexity advanced --bpmn-fallback auto --quiet --save-bpmn outputs/employee-onboarding.bpmn
```

Validate generated files:

```bash
python -c "import glob, xml.etree.ElementTree as ET; [ET.parse(path) for path in glob.glob('outputs/*.bpmn')]; print('all xml ok')"
rg -n "bpmn:definitions|bpmn:laneSet|bpmndi:BPMNDiagram" outputs/*.bpmn
```
