# RetailIQ — System Flow

---

## 1. High-Level Flow

```mermaid
flowchart LR
    A["👤 User\nasks a question"] --> B["🖥️ Browser\nindex.html"]
    B -->|"POST /chat"| C["⚙️ FastAPI\nmain.py"]
    C --> D["🧠 Gemini\norchestrator"]
    D -->|"function_call"| E["🔧 Tool\ndispatcher"]
    E -->|"MongoDB query"| F["🍃 MongoDB\nretail_db"]
    F -->|"documents"| E
    E -->|"result"| D
    D -->|"final answer"| C
    C -->|"JSON response"| B
    B --> A
```

**In plain English:**
- User types a question → browser sends it to FastAPI
- FastAPI calls Gemini with the question + tool schemas
- Gemini picks a tool → FastAPI runs the matching MongoDB query
- Query result goes back to Gemini → Gemini writes a plain-English answer
- Answer returns to browser and renders in the chat bubble

---

## 2. Stack at Each Layer

### Frontend
| What | Library / Tech | Purpose |
|------|---------------|---------|
| UI rendering | Vanilla HTML + CSS + JS | No build step, open directly in browser |
| Fonts | Google Fonts — Inter + JetBrains Mono | Typography |
| HTTP calls | Native `fetch()` API | `POST /chat`, `GET /health` |
| State | JS variable `conversationHistory[]` | Stores full multi-turn chat in memory |

### Backend
| What | Library / Tech | Purpose |
|------|---------------|---------|
| Web framework | `FastAPI` | Exposes REST endpoints, validates request/response models |
| ASGI server | `uvicorn` | Runs the FastAPI app with hot-reload |
| LLM client | `google-genai` | Calls Gemini 2.5 Flash with function declarations |
| DB driver | `pymongo` | Synchronous MongoDB queries and aggregations |
| Config | `python-dotenv` | Loads `GEMINI_API_KEY` and `MONGO_URI` from `.env` |
| Data models | `pydantic` (built into FastAPI) | `ChatRequest`, `ChatResponse`, `Message` models |

### Database
| What | Detail |
|------|--------|
| Engine | MongoDB Community 8.3.4 (local) |
| Database | `retail_db` |
| Collection | `inventory` |
| Documents | 150 total (5 stores × 30 products) |
| Indexes | `store_id`, `category`, `product_id`, `text(product_name, category)` |

### External API
| What | Detail |
|------|--------|
| Provider | Google AI Studio |
| Model | `gemini-2.5-flash` |
| Feature used | Function Calling (tool use) |
| Auth | `GEMINI_API_KEY` in `.env` |

---

## 3. Component Communication

```mermaid
flowchart TD
    subgraph Browser
        HTML["index.html\n• fetch POST /chat\n• stores history[]"]
    end

    subgraph FastAPI["FastAPI (main.py)"]
        ROUTE["POST /chat\nvalidates ChatRequest\ncalls gemini_client.chat()"]
        HEALTH["GET /health\npings MongoDB\nreturns record count"]
        ROOT["GET /\nserves index.html\nFileResponse"]
    end

    subgraph Orchestrator["gemini_client.py"]
        BUILD["1. Build contents[]\nfrom history"]
        CALL["2. Call Gemini\nwith tool schemas"]
        LOOP["3. Function-call loop\nmax 3 iterations"]
        DISPATCH["4. execute_tool(name, args)"]
        ANSWER["5. Extract final text"]
    end

    subgraph Tools["tools.py"]
        T1["get_inventory()"]
        T2["get_low_stock()"]
        T3["get_store_summary()"]
        T4["search_products()"]
        T5["get_top_products()"]
        T6["compare_stores()"]
    end

    subgraph MongoDB
        COL["retail_db.inventory\ncol.find()\ncol.aggregate()"]
    end

    HTML -->|"{ message, history }"| ROUTE
    ROUTE --> BUILD
    BUILD --> CALL
    CALL --> LOOP
    LOOP --> DISPATCH
    DISPATCH --> T1 & T2 & T3 & T4 & T5 & T6
    T1 & T2 & T3 & T4 & T5 & T6 --> COL
    COL --> DISPATCH
    DISPATCH --> LOOP
    LOOP --> ANSWER
    ANSWER -->|"{ answer, tool_used, data }"| ROUTE
    ROUTE -->|"ChatResponse JSON"| HTML
    HTML -.->|"every 30s"| HEALTH
```

**Key points:**
- Frontend ↔ FastAPI: plain HTTP JSON
- FastAPI ↔ Gemini: `google-genai` SDK (HTTPS to `generativelanguage.googleapis.com`)
- FastAPI ↔ MongoDB: `pymongo` over TCP to `localhost:27017`
- No message queue, no cache — everything is synchronous and stateless per request

---

## 4. How Each Component Works Behind the Scene

### 4a. `index.html` — Frontend

```
Page loads
  └─ checkHealth() → GET /health every 30s → updates sidebar dots
  └─ conversationHistory = []   ← in-memory, cleared on refresh

User clicks Send
  └─ sendMessage()
       ├─ appends user bubble to DOM
       ├─ pushes { role:"user", content } to conversationHistory
       ├─ shows typing dots animation
       ├─ fetch POST /chat with { message, history: conversationHistory[:-1] }
       └─ on response:
            ├─ appendAssistantMessage({ answer, tool_used, data })
            ├─ renders tool badge  ← "⚡ get_low_stock"
            ├─ builds HTML table from data.records[]
            └─ pushes { role:"assistant" } to conversationHistory
```

**Multi-turn:** Every request sends the full history so Gemini can answer follow-up questions like *"what about store S002?"* without losing context.

---

### 4b. `main.py` — FastAPI

```
App starts
  └─ mounts /static → ../frontend/
  └─ registers CORS (allow_origins=["*"])
  └─ imports gemini_client (initialises Gemini client)
  └─ imports tools (opens MongoDB connection)

POST /chat
  ├─ Pydantic validates ChatRequest { message: str, history: Message[] }
  ├─ guards: empty message → 400, missing API key → 500
  ├─ calls gemini_client.chat(message, history)
  └─ returns ChatResponse { answer, tool_used, tool_args, data }

GET /health
  ├─ calls col.database.client.server_info()   ← MongoDB ping
  ├─ counts documents in collection
  └─ returns { status, mongodb, inventory_records }
```

---

### 4c. `gemini_client.py` — Orchestrator

```mermaid
flowchart TD
    A["chat(user_message, history)"] --> B["Build contents[]\nfrom history list"]
    B --> C["Append current user message\nto contents[]"]
    C --> D["_generate_with_retry(contents, config)"]
    D --> E{"Gemini response\nhas function_call?"}
    E -->|"Yes"| F["Extract fn_call.name\n+ fn_call.args"]
    F --> G["execute_tool(name, args)\n→ runs MongoDB query"]
    G --> H["Append model turn\nto contents[]"]
    H --> I["Append FunctionResponse\nto contents[]"]
    I -->|"loop again (max 3×)"| D
    E -->|"No — text answer"| J["Extract part.text\nfrom response"]
    J --> K["Return { answer, tool_used,\ntool_args, data }"]
```

**Retry logic:**
```
_generate_with_retry(contents, config, max_retries=3)
  attempt 0 → API call
  429 hit?  → wait 5s  → attempt 1
  429 again → wait 10s → attempt 2
  429 again → raise ClientError → caught in chat()
             → return user-friendly ⚠️ message instead of crashing
```

---

### 4d. `tools.py` — MongoDB Query Functions

**Dispatcher:**
```python
TOOL_MAP = { "get_inventory": get_inventory, ... }

execute_tool(name, args)
  └─ fn = TOOL_MAP[name]
  └─ return fn(**args)        ← keyword args from Gemini's fn_call.args
```

**Per-tool MongoDB operation:**

| Tool | MongoDB operation | Key filter |
|------|-------------------|-----------|
| `get_inventory` | `col.find(query)` | store_id, category, product_name, qty range |
| `get_low_stock` | `col.find({ $expr: { $lte: ["$quantity","$reorder_level"] } })` | + store, category |
| `get_store_summary` | `col.aggregate([$match, $group, $project, $sort])` | optional store_id |
| `search_products` | `col.find({ $text: { $search: q } })` with textScore sort | fallback: regex |
| `get_top_products` | `col.aggregate([$match, $addFields, $sort, $limit, $project])` | sort by qty or value |
| `compare_stores` | delegates to `get_store_summary(store_id=None)` | all stores |

---

### 4e. `seed_data.py` — Data Generation

```
Run once on first setup

5 stores × 30 products = 150 documents

Per document:
  ├─ quantity:  20% chance it's BELOW reorder_level (simulates low stock)
  │             80% chance it's reorder_level → 8× reorder_level
  ├─ price:     base_price × uniform(0.90, 1.10)   ← store-level variation
  └─ last_updated: random date in last 30 days

After insert:
  └─ creates 4 indexes for fast queries
```

---

## 5. Full Code Flow (End-to-End)

```mermaid
sequenceDiagram
    actor User
    participant Browser as index.html
    participant FastAPI as main.py
    participant Orchestrator as gemini_client.py
    participant Gemini as Gemini 2.5 Flash
    participant Dispatcher as tools.py
    participant DB as MongoDB

    User->>Browser: "Which products are low on stock?"
    Browser->>FastAPI: POST /chat { message, history[] }
    FastAPI->>Orchestrator: chat(message, history)
    Orchestrator->>Orchestrator: build contents[] from history
    Orchestrator->>Gemini: generateContent(contents, tools=[6 schemas])
    Gemini-->>Orchestrator: FunctionCall { name:"get_low_stock", args:{} }
    Orchestrator->>Dispatcher: execute_tool("get_low_stock", {})
    Dispatcher->>DB: col.find({ $expr: { $lte: [$quantity, $reorder_level] } })
    DB-->>Dispatcher: 28 matching documents
    Dispatcher-->>Orchestrator: { count:28, records:[...] }
    Orchestrator->>Gemini: generateContent(contents + FunctionResponse)
    Gemini-->>Orchestrator: Text answer summarising 28 records
    Orchestrator-->>FastAPI: { answer, tool_used:"get_low_stock", data:{...} }
    FastAPI-->>Browser: ChatResponse JSON
    Browser->>User: Renders bubble + "⚡ get_low_stock" badge + data table
```

---

## 6. Edge Cases & How They're Handled

| Edge Case | Where it happens | How it's handled |
|-----------|-----------------|-----------------|
| **429 rate-limit** from Gemini | `gemini_client.py` | `_generate_with_retry()` — 3 attempts with 5s/10s/20s backoff; after all retries, returns a user-friendly ⚠️ message |
| **MongoDB not running** | `main.py GET /health` | `server_info()` raises, returns HTTP 503 with error detail |
| **Empty message** | `main.py POST /chat` | Guard check → HTTP 400 before hitting Gemini |
| **Missing API key** | `main.py POST /chat` | `os.getenv()` check → HTTP 500 with clear message |
| **Unknown tool name** | `tools.py execute_tool()` | Returns `{ "error": "Unknown tool: <name>" }` — Gemini sees the error and retries or answers differently |
| **MongoDB query error** | `tools.py execute_tool()` | `try/except` → returns `{ "error": str(e) }` instead of crashing |
| **Text index missing** | `tools.py search_products()` | Falls back from `$text` search to regex `$or` on product_name + category |
| **Gemini skips tool** | `gemini_client.py` loop | `fn_call is None` → breaks loop immediately, uses whatever text Gemini returned |
| **Gemini loops > 3×** | `gemini_client.py` | `max_iterations = 3` hard cap; returns last response |
| **No answer text in response** | `gemini_client.py` | `if response:` guard; returns empty string instead of AttributeError |
| **CORS (file:// → localhost)** | `main.py` | `allow_origins=["*"]` — open CORS for local dev |
| **Quota exhausted for the day** | `gemini_client.py` | After retries, readable ⚠️ message rendered in chat bubble |

---

## 7. Project File Map

```
retail-chatbot/
│
├── frontend/
│   └── index.html          ← entire UI: HTML + CSS + JS in one file
│
├── backend/
│   ├── main.py             ← FastAPI: routes, CORS, static file serving
│   ├── gemini_client.py    ← Gemini orchestrator + retry logic
│   ├── tools.py            ← 6 MongoDB query functions + dispatcher
│   ├── seed_data.py        ← one-time DB seeder (run manually)
│   ├── requirements.txt    ← fastapi, uvicorn, pymongo, google-genai, python-dotenv
│   ├── .env                ← GEMINI_API_KEY + MONGO_URI (not committed)
│   └── .env.example        ← template for .env
│
├── README.md               ← quick-start guide
├── ARCHITECTURE.md         ← component overview
└── system-flow.md          ← this file
```
