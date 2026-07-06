# 🛒 RetailIQ — Talk to Your Inventory Data

A conversational AI chatbot that lets you query retail store inventory data in natural language.
Powered by **Google Gemini** (function/tool calling) + **FastAPI** + **MongoDB**.

---

## 📁 Project Structure

```
retail-chatbot/
├── backend/
│   ├── main.py           # FastAPI app
│   ├── tools.py          # MongoDB query functions
│   ├── gemini_client.py  # Gemini function-calling orchestration
│   ├── seed_data.py      # Seed script (run once)
│   ├── requirements.txt
│   └── .env              # Your API key (create from .env.example)
└── frontend/
    └── index.html        # Open directly in browser
```

---

## 🚀 Quick Start

### 1. Prerequisites
- Python 3.10+
- MongoDB running on `localhost:27017`
- A [Google Gemini API key](https://aistudio.google.com/app/apikey)

### 2. Install dependencies

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Set your Gemini API key

```bash
cp .env.example .env
# Edit .env and paste your GEMINI_API_KEY
```

### 4. Seed MongoDB with dummy data

```bash
python seed_data.py
```

You should see 150 inventory records inserted across 5 stores.

### 5. Start the API server

```bash
uvicorn main:app --reload
```

API runs at: http://localhost:8000
Health check: http://localhost:8000/health

### 6. Open the chat UI

Open `frontend/index.html` in your browser — no build step needed!

---

## 💬 Sample Questions

- "Which products are low on stock?"
- "Compare all stores by inventory value"
- "Show me all Electronics at the Downtown Flagship"
- "Top 5 products by quantity at store S003"
- "What is the total inventory value of Westside Mall?"
- "Find all products with less than 10 units across all stores"
- "Are there any Footwear items that need restocking in Los Angeles?"

---

## 🏗️ Architecture

```
Browser (index.html)
   │  POST /chat
   ▼
FastAPI Backend
   │  Gemini function-calling
   ▼
MongoDB (retail_db.inventory)
```

## 🔧 API Endpoints

| Method | Path      | Description               |
|--------|-----------|---------------------------|
| GET    | /health   | Check API + MongoDB status |
| POST   | /chat     | Send a message, get answer |
| GET    | /schema   | Sample inventory document  |
