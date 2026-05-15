# ChromaDB Manager

Web UI สำหรับจัดการ ChromaDB — ดู/สร้าง/ลบ collection, browse documents, semantic search, ดู stats

## ติดตั้ง

```bash
pip install -r requirements.txt
```

## รัน

```bash
# default: เชื่อม localhost:8000 + Ollama 10.20.41.229
uvicorn app:app --host 0.0.0.0 --port 8765 --reload

# กำหนด env ได้
CHROMA_HOST=192.168.1.10 \
CHROMA_PORT=8000 \
CHROMA_AUTH_TOKEN=your-token \
OLLAMA_HOST=http://10.20.41.229:11434 \
OLLAMA_MODEL=bge-m3 \
uvicorn app:app --host 0.0.0.0 --port 8765
```

เปิด browser: **http://localhost:8765**

## ฟีเจอร์

### Collections
- ดูรายการ collection ทั้งหมด (ชื่อ + จำนวน docs)
- สร้าง collection ใหม่ (พร้อม description metadata)
- ลบ collection (ยืนยันก่อน)

### Documents
- Browse แบบ pagination (10/20/50/100 ต่อหน้า)
- ดูรายละเอียด: full text, metadata, embedding preview
- เพิ่ม document ใหม่ — auto-embed ผ่าน Ollama bge-m3
  - กรอก ID เองหรือให้สุ่ม
  - เพิ่ม metadata key-value ได้หลายตัว
- ลบ document

### Semantic Search
- ค้นด้วยข้อความ → embed → query
- ปรับ `n_results` ได้
- ใส่ metadata filter เป็น JSON ได้ เช่น `{"language": "th"}`
- Distance bar สีเขียว/เหลือง/แดง

### Stats
- จำนวนเอกสารทั้งหมด
- Metadata keys coverage (กี่ % ของ docs มี key นั้น)
- Progress bar visualization

## API Endpoints

| Method | Path | คำอธิบาย |
|---|---|---|
| GET | `/api/health` | heartbeat check |
| GET | `/api/config` | config (host/model) |
| GET | `/api/collections` | list ทุก collection |
| POST | `/api/collections` | สร้าง collection |
| DELETE | `/api/collections/{name}` | ลบ collection |
| GET | `/api/collections/{name}/documents?offset=0&limit=20` | list docs |
| GET | `/api/collections/{name}/documents/{id}` | ดู doc + embedding |
| POST | `/api/collections/{name}/documents` | เพิ่ม doc |
| PUT | `/api/collections/{name}/documents/{id}` | แก้ doc |
| DELETE | `/api/collections/{name}/documents/{id}` | ลบ doc |
| POST | `/api/collections/{name}/search` | semantic search |
| GET | `/api/collections/{name}/stats` | metadata stats |

## โครงสร้างไฟล์

```
.
├── app.py              # FastAPI backend
├── index.html          # Frontend (Alpine.js + Tailwind via CDN)
├── requirements.txt
└── README.md
```

## ส่วนขยายในอนาคต

- Bulk upload ผ่าน CSV/JSON
- Edit document metadata inline
- Filter documents โดยใช้ metadata picker (UI แทน raw JSON)
- Export collection เป็นไฟล์
- Multi-language UI toggle (TH/EN)


# 1. สร้าง venv
python3 -m venv venv

# 2. เปิดใช้งาน
source venv/bin/activate          # Linux/Mac
# หรือ
venv\Scripts\activate             # Windows

# 3. ติดตั้ง dependencies
pip install -r requirements.txt

# 4. รันเซิร์ฟเวอร์
uvicorn app:app --host 0.0.0.0 --port 8765 --reload