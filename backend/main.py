"""
main.py
FastAPI application — exposes /chat, /health endpoints.
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import Optional
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

from gemini_client import chat
from tools import col  # reuse the same mongo connection

# ── App setup ─────────────────────────────────────────────────────────────────
app = FastAPI(title="Retail Inventory Chatbot API", version="1.0.0")

# Serve the frontend static files
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

# Allow the local HTML file (file://) and any localhost port to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Request / Response models ─────────────────────────────────────────────────

class Message(BaseModel):
    role: str      # "user" | "assistant"
    content: str

class ChatRequest(BaseModel):
    message: str
    history: list[Message] = []

class ChatResponse(BaseModel):
    answer: str
    tool_used: Optional[str] = None
    tool_args: Optional[dict] = None
    data: Optional[dict] = None

# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    """Serve the chat UI."""
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/health")
async def health():
    """Check API + MongoDB connectivity."""
    try:
        col.database.client.server_info()
        doc_count = col.count_documents({})
        return {
            "status": "ok",
            "mongodb": "connected",
            "inventory_records": doc_count,
        }
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"MongoDB error: {e}")


@app.post("/chat", response_model=ChatResponse)
async def chat_endpoint(req: ChatRequest):
    """Send a user message and get an AI-generated answer backed by live MongoDB data."""
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    if not os.getenv("GEMINI_API_KEY"):
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY not set in environment")

    try:
        result = chat(
            user_message=req.message,
            history=[m.model_dump() for m in req.history],
        )
        return ChatResponse(**result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/schema")
async def schema():
    """Return a sample document so the UI can show what data looks like."""
    sample = col.find_one({}, {"_id": 0})
    if sample and "last_updated" in sample:
        sample["last_updated"] = str(sample["last_updated"])
    return {"sample": sample}
