# RetailIQ — System Design

---

# Part 1: High-Level Design (HLD)

## 1.1 System Context

```mermaid
graph LR
    U["👤 User"] -->|"Natural language\nquestion"| APP["🛒 RetailIQ\nApplication"]
    APP -->|"Plain-English\nanswer + data"| U
    APP -->|"API call"| GEM["🤖 Google Gemini\n(External API)"]
    GEM -->|"Tool call\nor answer"| APP
    APP -->|"DB queries"| MDB["🍃 MongoDB\n(Local)"]
    MDB -->|"Documents"| APP
```

> **RetailIQ is 3 systems connected together:**
> - A browser-based chat UI (presentation)
> - A Python API server (logic + orchestration)
> - A MongoDB database (storage)
>
> Plus one external dependency: Google Gemini API (intelligence).

---

## 1.2 High-Level Architecture

```mermaid
graph TB
    subgraph PRESENTATION["Presentation Layer"]
        FE["🖥️ Single-Page Chat UI\n(index.html)\n──────────────\nHTML + CSS + JS\nNo framework · No build step"]
    end

    subgraph APPLICATION["Application Layer"]
        API["⚙️ REST API\n(FastAPI · Python)\n──────────────\nPOST /chat\nGET /health\nGET /schema"]
        ORCH["🧠 LLM Orchestrator\n(gemini_client.py)\n──────────────\nPrompt engineering\nTool-call loop\nRetry with backoff"]
        TOOL["🔧 Query Engine\n(tools.py)\n──────────────\n6 parameterised\nMongoDB functions"]
    end

    subgraph INTELLIGENCE["Intelligence Layer"]
        LLM["🤖 Gemini 2.5 Flash\n──────────────\nFunction calling\nNatural language → tool selection\nResult → human-readable answer"]
    end

    subgraph DATA["Data Layer"]
        DB["🍃 MongoDB\n──────────────\nretail_db.inventory\n150 documents\n4 indexes"]
        SEED["🌱 Seed Script\n──────────────\nseed_data.py\n(run once)"]
    end

    subgraph CONFIG["Config"]
        ENV["🔑 .env\nGEMINI_API_KEY\nMONGO_URI"]
    end

    FE -->|"HTTP\nJSON"| API
    API --> ORCH
    ORCH -->|"generateContent\n+ 6 tool schemas"| LLM
    LLM -->|"FunctionCall\n{name, args}"| ORCH
    ORCH --> TOOL
    TOOL -->|"pymongo\nfind / aggregate"| DB
    SEED -.->|"one-time insert"| DB
    ENV -.->|"startup config"| ORCH
    ENV -.->|"startup config"| TOOL
```

---

## 1.3 Layer Responsibilities

| Layer | Responsibility | Doesn't do |
|-------|---------------|------------|
| **Presentation** | Render chat, send HTTP requests, show results | No business logic, no DB access, no AI calls |
| **Application — API** | Route requests, validate inputs, return JSON | No MongoDB queries directly, no LLM prompts |
| **Application — Orchestrator** | Build prompts, manage tool-call loop, handle retries | No HTTP routing, no raw DB access |
| **Application — Query Engine** | Execute parameterised MongoDB queries | No LLM interaction, no HTTP handling |
| **Intelligence** | Decide which tool to call, generate final answer | No database access, no application logic |
| **Data** | Store and index inventory documents | No business logic |

---

## 1.4 Communication Protocols

```
Browser ──────── HTTP/JSON ──────── FastAPI
FastAPI ──────── Python calls ───── Orchestrator
Orchestrator ─── HTTPS/REST ─────── Gemini API  (generativelanguage.googleapis.com)
Orchestrator ─── Python calls ───── Tool Dispatcher
Tool Dispatcher ─ TCP/Binary ────── MongoDB  (Wire Protocol, localhost:27017)
```

---

## 1.5 Data Stores

| Store | Type | Scope | Persistence |
|-------|------|-------|-------------|
| `retail_db.inventory` | MongoDB collection | 150 inventory records | Persistent — survives restarts |
| `conversationHistory[]` | JS array in browser | Chat messages for current session | Volatile — lost on page refresh |
| `.env` | File on disk | API keys, DB URI | Persistent — read at startup |

---

## 1.6 Deployment View

```
┌─────────────────────────────────────────────────────────────┐
│  localhost  (Developer Machine)                             │
│                                                             │
│  ┌──────────────┐   :8000   ┌──────────────┐               │
│  │   Browser    │◄─────────►│   FastAPI     │               │
│  │  index.html  │  HTTP     │   uvicorn     │               │
│  └──────────────┘           └──────┬───────┘               │
│                                    │ pymongo                │
│                              :27017│                        │
│                             ┌──────▼───────┐               │
│                             │   MongoDB    │               │
│                             │   mongod     │               │
│                             └──────────────┘               │
└────────────────────────────────┬────────────────────────────┘
                                 │ HTTPS
                           ┌─────▼──────┐
                           │ Google AI  │
                           │ Gemini API │
                           └────────────┘
```

---
---

# Part 2: Low-Level Design (LLD)

## 2.1 Module Dependency Graph

```mermaid
graph TD
    MAIN["main.py"] -->|imports| GC["gemini_client.py"]
    MAIN -->|imports| TOOLS_COL["tools.col\n(MongoDB collection ref)"]
    GC -->|imports| TOOLS_EXEC["tools.execute_tool()"]
    GC -->|imports| GENAI["google.genai\n(SDK)"]
    GC -->|imports| DOTENV["python-dotenv"]
    TOOLS_EXEC -->|uses| PYMONGO["pymongo.MongoClient"]
    MAIN -->|uses| FASTAPI["fastapi.FastAPI"]
    MAIN -->|uses| STARLETTE["starlette.StaticFiles\nstarlette.FileResponse"]
    MAIN -->|uses| PYDANTIC["pydantic.BaseModel"]
```

---

## 2.2 Class & Data Model Diagram

```mermaid
classDiagram
    class Message {
        +str role
        +str content
    }

    class ChatRequest {
        +str message
        +list~Message~ history
    }

    class ChatResponse {
        +str answer
        +str? tool_used
        +dict? tool_args
        +dict? data
    }

    class InventoryDocument {
        +str store_id
        +str store_name
        +str store_city
        +str product_id
        +str product_name
        +str category
        +int quantity
        +float price
        +int reorder_level
        +datetime last_updated
    }

    class FunctionDeclaration {
        +str name
        +str description
        +Schema parameters
    }

    ChatRequest --> Message : contains 0..*
    ChatResponse --> ChatRequest : responds to
    FunctionDeclaration --> InventoryDocument : queries
```

---

## 2.3 API Endpoint Specifications

### `POST /chat`

```
Request:
  {
    "message":  "Which products are low on stock?",
    "history":  [
      { "role": "user",      "content": "..." },
      { "role": "assistant", "content": "..." }
    ]
  }

Response (200):
  {
    "answer":    "Here are the low-stock items...",
    "tool_used": "get_low_stock",
    "tool_args": {},
    "data":      { "count": 28, "records": [...] }
  }

Error responses:
  400 — Empty message
  500 — Missing GEMINI_API_KEY
  500 — Gemini/MongoDB unexpected error
  503 — MongoDB connection failure (health only)
```

### `GET /health`

```
Response (200):
  { "status": "ok", "mongodb": "connected", "inventory_records": 150 }

Response (503):
  { "detail": "MongoDB error: ..." }
```

---

## 2.4 Tool Function Signatures

```python
# tools.py — all return dict

get_inventory(
    store_id:     str | None,     # "S001"
    category:     str | None,     # "Electronics"
    product_name: str | None,     # "Earbuds" (partial match)
    min_qty:      int | None,     # 10
    max_qty:      int | None,     # 50
) → { count: int, records: list[dict] }

get_low_stock(
    store_id: str | None,
    category: str | None,
) → { count: int, records: list[dict] }

get_store_summary(
    store_id: str | None,         # None = all stores
) → { stores: list[dict] }       # each: store_id, name, total_skus, total_qty, total_value, low_stock_count

search_products(
    query_text: str,              # required
) → { count: int, records: list[dict] }

get_top_products(
    n:        int  = 5,           # how many
    sort_by:  str  = "quantity",  # "quantity" | "value"
    store_id: str | None,
    category: str | None,
) → { ranked_by: str, count: int, records: list[dict] }

compare_stores() → { stores: list[dict] }    # delegates to get_store_summary(None)
```

---

## 2.5 MongoDB Query Patterns

```mermaid
flowchart LR
    subgraph FIND["col.find()"]
        A1["get_inventory\n→ filter: store_id, category,\nproduct_name (regex),\nqty range ($gte/$lte)\n→ sort: store_id\n→ limit: 50"]
        A2["get_low_stock\n→ filter: $expr $lte\nquantity vs reorder_level\n→ sort: store_id, quantity\n→ limit: 50"]
        A3["search_products\n→ $text search\nor regex fallback\n→ sort: textScore\n→ limit: 30"]
    end

    subgraph AGG["col.aggregate()"]
        B1["get_store_summary\n→ $match (optional store)\n→ $group by store\n  sum: skus, qty, value\n  cond: low_stock_count\n→ $project\n→ $sort by store_id"]
        B2["get_top_products\n→ $match (optional store/cat)\n→ $addFields: sort_value\n→ $sort desc\n→ $limit n\n→ $project + inventory_value"]
    end
```

---

## 2.6 Orchestrator — Internal State Machine

```mermaid
stateDiagram-v2
    [*] --> BuildContents : chat() called
    BuildContents --> CallGemini : contents[] ready

    CallGemini --> CheckResponse : API response received
    CallGemini --> RetryBackoff : 429 rate-limit

    RetryBackoff --> CallGemini : after wait (5s/10s/20s)
    RetryBackoff --> RateLimitMsg : max retries exhausted

    CheckResponse --> ExtractFnCall : has function_call?
    ExtractFnCall --> ExecuteTool : Yes — extract name + args
    ExtractFnCall --> ExtractText : No — plain text answer

    ExecuteTool --> AppendResult : tool returns data
    AppendResult --> CallGemini : loop (max 3×)

    ExtractText --> ReturnAnswer : answer ready
    RateLimitMsg --> ReturnAnswer : graceful fallback

    ReturnAnswer --> [*]
```

**State descriptions:**

| State | What happens |
|-------|-------------|
| **BuildContents** | Convert `history[]` to Gemini content format, append current user message |
| **CallGemini** | `_generate_with_retry()` → `client.models.generate_content()` with tool schemas |
| **RetryBackoff** | `ClientError` with code 429 → `time.sleep(5/10/20)` → retry |
| **RateLimitMsg** | All 3 retries failed → return ⚠️ message to user instead of crashing |
| **CheckResponse** | Iterate over `candidate.content.parts` looking for `function_call` |
| **ExtractFnCall** | Pull `fn_call.name` and `fn_call.args` from the Gemini response part |
| **ExecuteTool** | `execute_tool(name, args)` → dispatches to the right `tools.py` function |
| **AppendResult** | Add model turn + `FunctionResponse` to `contents[]`, loop back to Gemini |
| **ExtractText** | Concatenate all `part.text` from the final response |
| **ReturnAnswer** | Return `{ answer, tool_used, tool_args, data }` to FastAPI |

---

## 2.7 Frontend — Event Flow

```mermaid
sequenceDiagram
    participant User
    participant DOM as DOM / UI
    participant JS as JavaScript Logic
    participant API as FastAPI Backend

    Note over DOM: Page load
    JS->>API: GET /health
    API-->>JS: { status, records }
    JS->>DOM: Update sidebar dots (🟢/🔴)

    Note over User: Types question + Enter
    User->>DOM: Input event
    DOM->>JS: sendMessage()
    JS->>DOM: Append user bubble
    JS->>JS: Push to conversationHistory[]
    JS->>DOM: Show typing indicator (3 dots)
    JS->>API: POST /chat { message, history }
    API-->>JS: { answer, tool_used, data }
    JS->>DOM: Remove typing indicator
    JS->>DOM: Append assistant bubble
    JS->>DOM: Show tool badge ("⚡ get_low_stock")
    JS->>DOM: Build collapsible data table
    JS->>JS: Push assistant msg to history
    JS->>DOM: scrollToBottom()
```

---

## 2.8 Seed Data Generation Logic

```mermaid
flowchart TD
    START["seed_data.py"] --> DROP["Drop existing\ninventory collection"]
    DROP --> LOOP["For each store (5)\n  For each product (30)"]
    LOOP --> QTY{"random() < 0.2?"}
    QTY -->|"Yes (20%)"| LOW["quantity = random\n0 → reorder_level - 1\n(simulate low stock)"]
    QTY -->|"No (80%)"| OK["quantity = random\nreorder_level → 8× reorder_level"]
    LOW --> PRICE["price = base_price\n× random(0.90, 1.10)"]
    OK --> PRICE
    PRICE --> DATE["last_updated =\nbase_date - random(0..30) days"]
    DATE --> DOC["Build document dict"]
    DOC --> LOOP
    LOOP -->|"150 docs ready"| INSERT["insert_many(records)"]
    INSERT --> INDEX["Create 4 indexes\nstore_id · category\nproduct_id · text"]
    INDEX --> DONE["Print summary\nper store"]
```

---

## 2.9 Error Handling Map

```
Frontend (index.html)
├── fetch fails (network)  → showToast("❌ Failed to connect to API")
├── res.ok === false       → showToast("❌ " + error.detail)
└── history.pop()          → removes failed user message from state

FastAPI (main.py)
├── empty message          → 400 { detail: "Message cannot be empty" }
├── missing API key        → 500 { detail: "GEMINI_API_KEY not set" }
├── chat() throws          → 500 { detail: str(e) }
└── MongoDB unreachable    → 503 { detail: "MongoDB error: ..." }

Orchestrator (gemini_client.py)
├── 429 rate-limit         → retry 3× with backoff
├── 429 after all retries  → return ⚠️ user-friendly message (no crash)
└── other ClientError      → re-raise → caught by main.py → 500

Tools (tools.py)
├── unknown tool name      → { "error": "Unknown tool: <name>" }
├── query exception        → { "error": str(e) }
└── text index missing     → fallback to regex search
```

---

## 2.10 Index Strategy

```
Collection: retail_db.inventory

┌────────────────────┬──────────┬──────────────────────────────────┐
│ Index              │ Type     │ Speeds up                        │
├────────────────────┼──────────┼──────────────────────────────────┤
│ store_id           │ single   │ get_inventory, get_low_stock,    │
│                    │          │ get_store_summary, get_top        │
├────────────────────┼──────────┼──────────────────────────────────┤
│ category           │ single   │ get_inventory, get_low_stock,    │
│                    │          │ get_top_products                  │
├────────────────────┼──────────┼──────────────────────────────────┤
│ product_id         │ single   │ direct product lookups            │
├────────────────────┼──────────┼──────────────────────────────────┤
│ product_name +     │ text     │ search_products                   │
│ category           │ compound │ (full-text search with scoring)   │
└────────────────────┴──────────┴──────────────────────────────────┘
```
