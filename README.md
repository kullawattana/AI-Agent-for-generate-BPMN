# AI-Agent

โปรเจกต์ตัวอย่างการสร้าง `Supervisor Agent` และ `Sub-agent` 3 ตัวด้วย LangChain

## Architecture

- Supervisor Agent: ตัดสินใจว่าจะมอบหมายงานให้ sub-agent ตัวใด
- Sub-agent 1 (`planner`): วางแผนและแตกงานเป็นขั้นตอน
- Sub-agent 2 (`researcher`): วิเคราะห์บริบท สมมติฐาน และช่องว่างข้อมูล
- Sub-agent 3 (`critic`): รีวิวความเสี่ยง จุดอ่อน และข้อเสนอปรับปรุง

Supervisor จะเรียก sub-agent ผ่าน `tool calling` ของ LangChain แล้วสรุปผลลัพธ์กลับเป็นคำตอบเดียว

## Project Structure

```text
.
├── .env.example
├── requirements.txt
└── src
	├── main.py
	└── sub_agents.py
```

## Setup

1. สร้าง virtual environment
2. ติดตั้ง dependencies
3. ตั้งค่า `OPENAI_API_KEY`

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

แก้ค่าในไฟล์ `.env`:

```env
OPENAI_API_KEY=your_openai_api_key_here
```

## Run

```bash
python src/main.py "ช่วยวางแผนเปิดร้านกาแฟขนาดเล็ก พร้อมประเมินความเสี่ยง"
```

เลือกโมเดล/อุณหภูมิได้:

```bash
python src/main.py "ออกแบบแผนการเรียน AI 3 เดือน" --model gpt-4o-mini --temperature 0.2
```

ปิด log ภายในเอเจนต์:

```bash
python src/main.py "สรุปแผนการทำโปรเจกต์" --quiet
```
