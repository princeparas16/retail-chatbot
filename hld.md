# RetailIQ — High-Level Architecture

---

## System Components

```mermaid
graph TB
    subgraph USER["👤  User"]
        BROWSER["Browser\nindex.html"]
    end

    subgraph FRONTEND["🖥️  Frontend Layer"]
        direction TB
        UI_CHAT["Chat UI\n(Bubbles · History · Typing Indicator)"]
        UI_SIDE["Sidebar\n(Status · Suggestions · Clear)"]
        UI_DATA["Data Panel\n(Tool Badge · Raw Table)"]
    end

    subgraph BACKEND["⚙️  Backend Layer  —  Python · FastAPI"]
        direction TB
        MAIN["main.py\nREST API\nPOST /chat\nGET /health\nGET /schema\nGET / (UI)"]
        ORCH["gemini_client.py\nOrchestrator\n• Builds prompt + history\n• Sends tool schemas\n• Runs tool-call loop\n• Returns final answer"]
        RETRY["Rate-Limit Handler\n• 3 retries\n• Exponential backoff\n5s → 10s → 20s"]
        TOOLDISP["tools.py\nTool Dispatcher\nexecute_tool(name, args)"]
    end

    subgraph TOOLS["🔧  Query Tools  (MongoDB Functions)"]
        direction LR
        T1["get_inventory\nFiltered lookup"]
        T2["get_low_stock\nStock alerts"]
        T3["get_store_summary\nKPI aggregation"]
        T4["search_products\nFull-text search"]
        T5["get_top_products\nTop-N ranking"]
        T6["compare_stores\nSide-by-side"]
    end

    subgraph DB["🍃  Data Layer  —  MongoDB"]
        direction TB
        COL["retail_db.inventory\n150 documents\n5 Stores · 30 Products · 6 Categories"]
        IDX["Indexes\nstore_id · category\nproduct_id · text"]
        SEED["seed_data.py\n(one-time setup)"]
    end

    subgraph GEMINI["🤖  AI Layer  —  Google Gemini"]
        LLM["gemini-2.5-flash\n• Reads user question\n• Selects tool + args\n• Receives query result\n• Writes plain-English answer"]
        SCHEMA["6 FunctionDeclarations\n(tool schemas sent\nwith every request)"]
    end

    subgraph CONFIG["🔑  Config"]
        ENV[".env\nGEMINI_API_KEY\nMONGO_URI"]
    end

    %% User ↔ Frontend
    BROWSER --> UI_CHAT
    UI_CHAT --> UI_SIDE
    UI_CHAT --> UI_DATA

    %% Frontend ↔ Backend
    UI_CHAT -->|"POST /chat\n{ message, history[] }"| MAIN
    MAIN -->|"ChatResponse JSON\n{ answer, tool_used, data }"| UI_CHAT
    UI_SIDE -->|"GET /health\nevery 30s"| MAIN

    %% Backend internal
    MAIN --> ORCH
    ORCH --> RETRY
    ORCH --> TOOLDISP
    TOOLDISP --> T1 & T2 & T3 & T4 & T5 & T6

    %% Backend ↔ AI
    RETRY -->|"generateContent\n+ tool schemas"| LLM
    LLM -->|"FunctionCall\n{ name, args }"| RETRY
    SCHEMA --> LLM

    %% Tools ↔ DB
    T1 & T2 & T3 & T4 & T5 & T6 -->|"find() / aggregate()"| COL
    COL --> IDX
    SEED -.->|"seeds"| COL

    %% Config
    ENV -.->|"loaded at startup"| ORCH
    ENV -.->|"loaded at startup"| TOOLDISP

    %% Styles
    classDef userStyle    fill:#1e1e2e,stroke:#6366f1,color:#a5b4fc
    classDef feStyle      fill:#1a1b2e,stroke:#6366f1,color:#c7d2fe
    classDef beStyle      fill:#1a2030,stroke:#3b82f6,color:#93c5fd
    classDef toolStyle    fill:#162032,stroke:#06b6d4,color:#67e8f9
    classDef dbStyle      fill:#0f2020,stroke:#10b981,color:#6ee7b7
    classDef aiStyle      fill:#1f1535,stroke:#8b5cf6,color:#c4b5fd
    classDef cfgStyle     fill:#1f1a10,stroke:#f59e0b,color:#fcd34d

    class BROWSER userStyle
    class UI_CHAT,UI_SIDE,UI_DATA feStyle
    class MAIN,ORCH,RETRY,TOOLDISP beStyle
    class T1,T2,T3,T4,T5,T6 toolStyle
    class COL,IDX,SEED dbStyle
    class LLM,SCHEMA aiStyle
    class ENV cfgStyle
```

---

## Component Legend

| Component | Layer | What it is |
|-----------|-------|-----------|
| **Browser / index.html** | Frontend | Single HTML file — chat UI, sidebar, data panels. No build step. |
| **main.py** | Backend | FastAPI app. Entry point for all HTTP requests. Routes, validation, static file serving. |
| **gemini_client.py** | Backend | Orchestrator. Sends messages + tool schemas to Gemini. Runs the function-call loop. |
| **Rate-Limit Handler** | Backend | `_generate_with_retry()`. Catches 429 errors, waits, retries up to 3 times. |
| **tools.py** | Backend | 6 Python functions that query MongoDB. `execute_tool()` dispatches Gemini's chosen function. |
| **get_inventory** | Tool | General filtered lookup — store, category, product, qty range. |
| **get_low_stock** | Tool | Finds products where `quantity ≤ reorder_level`. |
| **get_store_summary** | Tool | Aggregation — total SKUs, qty, value, and low-stock count per store. |
| **search_products** | Tool | Full-text search across product names and categories. |
| **get_top_products** | Tool | Top N items ranked by quantity or inventory value. |
| **compare_stores** | Tool | Side-by-side comparison of all 5 stores. |
| **gemini-2.5-flash** | AI | LLM. Reads the question, picks a tool, receives the result, writes the answer. |
| **FunctionDeclarations** | AI | Tool schemas sent to Gemini on every request so it knows what tools are available. |
| **retail_db.inventory** | Database | MongoDB collection with 150 inventory documents. |
| **Indexes** | Database | `store_id`, `category`, `product_id`, text index on name+category — fast queries. |
| **seed_data.py** | Setup | One-time script. Generates and inserts the 150 dummy documents. |
| **.env** | Config | Holds `GEMINI_API_KEY` and `MONGO_URI`. Loaded at startup via `python-dotenv`. |

---

## Data Flow at a Glance

```
User types question
   │
   ▼
Browser  ──POST /chat──▶  FastAPI  ──chat()──▶  Gemini
                                                   │
                                          picks a tool + args
                                                   │
                                                   ▼
                                            tools.py  ──query──▶  MongoDB
                                                              ◀── documents
                                                   │
                                          Gemini writes answer
                                                   │
FastAPI  ◀──ChatResponse──  Orchestrator  ◀────────┘
   │
   ▼
Browser renders bubble + tool badge + data table
```

---

## Numbers at a Glance

| Metric | Value |
|--------|-------|
| Stores | 5 |
| Products per store | 30 |
| Total documents | 150 |
| Product categories | 6 (Apparel, Electronics, Footwear, Groceries, Home & Kitchen, Sports) |
| Query tools | 6 |
| Gemini model | gemini-2.5-flash |
| Max function-call iterations | 3 |
| Rate-limit retries | 3 (5s / 10s / 20s backoff) |
| API endpoints | 4 (`/`, `/chat`, `/health`, `/schema`) |
