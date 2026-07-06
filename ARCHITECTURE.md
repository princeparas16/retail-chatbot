# 🏗️ RetailIQ — System Architecture

## Overview

RetailIQ is a "Talk to Your Data" chatbot that converts natural language questions into live MongoDB queries using **Google Gemini 2.5 Flash** function/tool calling. The architecture is intentionally simple: a single-file HTML frontend, a Python FastAPI backend, and a local MongoDB database.

---

## Request / Response Lifecycle

```mermaid
flowchart TD
    USER["👤 User\nBrowser — index.html"]

    subgraph FRONTEND["🖥️ Frontend  (Single HTML File)"]
        UI["Chat UI\n─────────────────\n• Dark glassmorphism design\n• Sidebar: status + suggestions\n• Chat bubbles + typing indicator\n• Tool badge per response\n• Collapsible raw-data table"]
    end

    subgraph BACKEND["⚙️ Backend  (Python · FastAPI · localhost:8000)"]
        API["main.py\n─────────────────\nPOST /chat\nGET  /health\nGET  /schema\nGET  / → serves UI"]
        GC["gemini_client.py\n─────────────────\n• Builds content history\n• Sends tool schemas to Gemini\n• Runs function-call loop (max 3×)\n• Returns answer + metadata"]
        RETRY["_generate_with_retry()\n─────────────────\nExponential backoff\n5s → 10s → 20s\non 429 rate-limit"]
        TOOLS["tools.py\n─────────────────\nexecute_tool(name, args)\n↓\n6 MongoDB query functions"]
    end

    subgraph GEMINI["🤖 Google Gemini API"]
        LLM["gemini-2.5-flash\n─────────────────\n1. Reads user message\n2. Picks the right tool\n3. Returns FunctionCall\n4. Receives tool result\n5. Writes final answer"]
    end

    subgraph MONGO["🍃 MongoDB  (localhost:27017)"]
        DB["retail_db.inventory\n─────────────────\n150 documents\n5 stores · 30 products\n6 categories\nIndexes: store_id, category,\nproduct_id, text"]
    end

    USER -->|"Natural language question\nPOST /chat + history"| UI
    UI -->|"HTTP JSON"| API
    API -->|"message + history"| GC
    GC -->|"Content list + 6 tool schemas"| RETRY
    RETRY -->|"generateContent API call"| LLM
    LLM -->|"FunctionCall — e.g. get_low_stock()"| RETRY
    RETRY -->|"fn_call name + args"| GC
    GC -->|"execute_tool(name, args)"| TOOLS
    TOOLS -->|"find() / aggregate()"| DB
    DB -->|"JSON documents"| TOOLS
    TOOLS -->|"Result dict"| GC
    GC -->|"FunctionResponse → Gemini"| RETRY
    RETRY -->|"Second generateContent call"| LLM
    LLM -->|"Final text answer"| RETRY
    RETRY -->|"answer + tool_used + data"| GC
    GC -->|"ChatResponse"| API
    API -->|"{ answer, tool_used, tool_args, data }"| UI
    UI -->|"Bubble + tool badge + data table"| USER
```

---

## Component Breakdown

| File | Layer | Responsibility |
|------|-------|---------------|
| `frontend/index.html` | Frontend | Single-file chat UI. Manages conversation history, renders AI bubbles, shows tool badges and collapsible data tables. Makes `POST /chat` with full message history for multi-turn context. |
| `backend/main.py` | API | FastAPI entrypoint. Validates requests, wires the orchestrator, serves the HTML frontend at `/`, exposes `/health` and `/schema` for diagnostics. |
| `backend/gemini_client.py` | Orchestrator | Core brain. Converts history to Gemini content format, attaches all 6 tool schemas, runs the function-call loop, handles 429 rate-limit retries with exponential backoff. |
| `backend/tools.py` | Data Layer | Six MongoDB query functions. The `execute_tool()` dispatcher routes Gemini's chosen function call to the right Python function and returns JSON results. |
| `backend/seed_data.py` | Setup | One-time seeder. Generates 150 realistic dummy inventory records (5 stores × 30 products) with randomised quantities, prices, and dates. Creates all MongoDB indexes. |

---

## Tool Reference

Each tool is a **Gemini FunctionDeclaration** — Gemini reads the description and parameters to decide when and how to call it.

### `get_inventory`
> General-purpose filtered inventory lookup.

Queries inventory by any combination of `store_id`, `category`, `product_name`, `min_qty`, and `max_qty`. Returns up to 50 matching documents sorted by store.

```
"Show all Electronics at Westside Mall with more than 50 units"
"What Sports items does store S004 carry?"
```

---

### `get_low_stock`
> Stock alert — finds items that need reordering.

Returns products where `quantity ≤ reorder_level`. Optionally scoped to a specific store or category. Sorted by store then ascending quantity (worst first).

```
"Which products are running low on stock?"
"Are there any Footwear items that need restocking in Los Angeles?"
```

---

### `get_store_summary`
> Per-store KPI aggregation.

Runs a MongoDB `$group` aggregation to compute: total SKUs, total quantity, total inventory value (`quantity × price`), and low-stock item count. Works for a single store or all 5 at once.

```
"What is the total inventory value of the Downtown Flagship?"
"Give me a summary of all stores"
```

---

### `search_products`
> Full-text product search.

Uses MongoDB's text index on `product_name` and `category` to find relevant products across all stores, ranked by relevance score. Falls back to regex if the text index isn't available.

```
"Find anything related to yoga"
"Search for coffee products"
```

---

### `get_top_products`
> Top N ranking by quantity or dollar value.

Returns the top N products sorted by either raw `quantity` or computed `inventory_value` (`price × quantity`). Optionally filtered by store or category.

```
"Top 5 products by quantity at store S003"
"What are the most valuable items across all stores?"
```

---

### `compare_stores`
> Side-by-side store comparison.

Calls `get_store_summary()` for all 5 stores at once. No arguments required. Ideal for cross-store benchmarking questions.

```
"Compare all stores by inventory value"
"Which store has the most products in stock?"
```

---

## Data Schema

```
Collection: retail_db.inventory
─────────────────────────────────────────────────
Field           Type        Example
─────────────────────────────────────────────────
store_id        string      "S001"
store_name      string      "Downtown Flagship"
store_city      string      "New York"
product_id      string      "P006"
product_name    string      "Wireless Earbuds"
category        string      "Electronics"
quantity        integer     87
price           float       94.49
reorder_level   integer     10
last_updated    datetime    2026-06-28T00:00:00
─────────────────────────────────────────────────

Indexes: store_id · category · product_id · text(product_name, category)

Stores   : S001 Downtown Flagship (New York)
           S002 Westside Mall (Los Angeles)
           S003 Lakeside Outlet (Chicago)
           S004 Midtown Central (Houston)
           S005 Harbor View Store (Seattle)

Categories: Apparel · Electronics · Footwear
            Groceries · Home & Kitchen · Sports
```

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Serves the chat UI (`index.html`) |
| `POST` | `/chat` | Main endpoint — accepts `{ message, history[] }`, returns `{ answer, tool_used, tool_args, data }` |
| `GET` | `/health` | Returns MongoDB connection status and record count |
| `GET` | `/schema` | Returns a sample inventory document for inspection |
