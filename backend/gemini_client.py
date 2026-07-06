"""
gemini_client.py
Gemini function-calling orchestration using the google-genai SDK.
Generates raw MongoDB queries to pass to execute_query.
"""

import json
import os
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import ClientError
from tools import execute_tool

load_dotenv()

# ── Gemini client ─────────────────────────────────────────────────────────────
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
MODEL = "gemini-2.5-flash"

# ── Tool / Function declarations ──────────────────────────────────────────────
# We now define a single generic tool that accepts raw MongoDB parameters.
TOOLS = [
    types.Tool(function_declarations=[
        types.FunctionDeclaration(
            name="execute_query",
            description=(
                "Execute a raw MongoDB query (find or aggregate) on the inventory collection. "
                "Use this for any database lookup, search, aggregation, or analytics request."
            ),
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "method": types.Schema(
                        type=types.Type.STRING,
                        description="The query method: 'find' (for basic queries) or 'aggregate' (for reports/grouping)."
                    ),
                    "query_json": types.Schema(
                        type=types.Type.STRING,
                        description=(
                            "A JSON-serialized string representing the MongoDB query filter dict (for 'find') "
                            "or the aggregation pipeline list of stages (for 'aggregate'). "
                            "Example find: '{\"quantity\": {\"$lte\": 15}, \"store_id\": \"S001\"}' "
                            "Example aggregate: '[{\"$group\": {\"_id\": \"$store_id\", \"total_qty\": {\"$sum\": \"$quantity\"}}}]'"
                        )
                    ),
                    "sort_json": types.Schema(
                        type=types.Type.STRING,
                        description=(
                            "Optional JSON-serialized string representing the sort criteria. "
                            "Only used when method is 'find'. E.g. '{\"quantity\": 1}' for ascending."
                        )
                    ),
                    "limit": types.Schema(
                        type=types.Type.INTEGER,
                        description="Max number of documents to return. Only used when method is 'find'. Default is 50."
                    ),
                },
                required=["method", "query_json"],
            ),
        )
    ])
]

# ── System prompt ─────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are a powerful retail inventory assistant with direct raw MongoDB query access
to the inventory collection of a retail chain with 5 stores.

Database Name: retail_db
Collection Name: inventory

Schema of each document in 'inventory':
{
  "store_id": "string",       // E.g. "S001" (Downtown Flagship), "S002" (Westside Mall), "S003" (Lakeside Outlet), "S004" (Midtown Central), "S005" (Harbor View Store)
  "store_name": "string",     // E.g. "Downtown Flagship"
  "store_city": "string",     // E.g. "New York", "Los Angeles", "Chicago", "Houston", "Seattle"
  "product_id": "string",     // E.g. "P001"
  "product_name": "string",   // E.g. "Blue Denim Jeans"
  "category": "string",       // E.g. "Apparel", "Electronics", "Footwear", "Groceries", "Home & Kitchen", "Sports"
  "quantity": integer,        // Current stock levels (e.g. 120)
  "price": double,            // Unit price (e.g. 49.99)
  "reorder_level": integer,   // Threshold for low-stock alerts (e.g. 20). Low stock = quantity <= reorder_level
  "last_updated": datetime    // ISO Date format
}

Indexes:
- store_id (single field)
- category (single field)
- product_id (single field)
- product_name + category (text index, allowing MongoDB $text search)

Instructions:
1. Always write raw MongoDB queries using the 'execute_query' tool.
2. For basic lookups, filtering, or string searches, use method 'find'.
   - Use regex for case-insensitive searches where appropriate, e.g. {"product_name": {"$regex": "jeans", "$options": "i"}}
3. For low-stock queries, compare 'quantity' and 'reorder_level' using $expr, e.g.:
   {"$expr": {"$lte": ["$quantity", "$reorder_level"]}}
4. For math operations, aggregates, rankings, store comparisons, or sums, use method 'aggregate'.
   - To compute inventory value, multiply: {"$multiply": ["$quantity", "$price"]}
   - Always group properly when aggregate is called. E.g., summing total values by store:
     [
       {"$group": {"_id": "$store_name", "total_val": {"$sum": {"$multiply": ["$quantity", "$price"]}}, "total_qty": {"$sum": "$quantity"}}},
       {"$project": {"store_name": "$_id", "total_value": {"$round": ["$total_val", 2]}, "total_qty": 1, "_id": 0}},
       {"$sort": {"total_value": -1}}
     ]
5. Make sure the JSON query structures are serialized correctly into the 'query_json' parameter.
6. Never fabricate numbers. Present the results returned from the database dynamically and format currency clearly (e.g. $1,234.56).
"""


# ── Retry helper ─────────────────────────────────────────────────────────────

def _generate_with_retry(contents, config, max_retries: int = 3):
    """Call Gemini with exponential backoff on 429 RESOURCE_EXHAUSTED."""
    for attempt in range(max_retries):
        try:
            return client.models.generate_content(
                model=MODEL,
                contents=contents,
                config=config,
            )
        except ClientError as e:
            if e.code == 429 and attempt < max_retries - 1:
                wait = 2 ** attempt * 5   # 5s, 10s, 20s
                print(f"[gemini] 429 rate-limit hit — retrying in {wait}s (attempt {attempt + 1}/{max_retries})")
                time.sleep(wait)
            else:
                raise


# ── Main chat function ────────────────────────────────────────────────────────

def chat(user_message: str, history: list[dict]) -> dict:
    """
    Send a user message (with conversation history) to Gemini.
    Handles function-calling loop and returns the final answer.
    """
    # Build conversation contents from history
    contents = []
    for msg in history:
        role = "user" if msg["role"] == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part(text=msg["content"])]))

    # Add current user message
    contents.append(types.Content(role="user", parts=[types.Part(text=user_message)]))

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=TOOLS,
    )

    tool_used = None
    tool_args = None
    data = None
    response = None

    try:
        # Function-calling loop
        max_iterations = 3
        for _ in range(max_iterations):
            response = _generate_with_retry(contents, config)

            candidate = response.candidates[0]

            # Check for function call
            fn_call = None
            for part in candidate.content.parts:
                if part.function_call and part.function_call.name:
                    fn_call = part.function_call
                    break

            if fn_call is None:
                # No tool call — extract final text
                break

            tool_used = fn_call.name
            tool_args = dict(fn_call.args)
            data = execute_tool(tool_used, tool_args)

            # Append model's function_call turn
            contents.append(candidate.content)

            # Append function response turn
            contents.append(types.Content(
                role="user",
                parts=[types.Part(
                    function_response=types.FunctionResponse(
                        name=tool_used,
                        response={"result": json.dumps(data, default=str)},
                    )
                )]
            ))

    except ClientError as e:
        if e.code == 429:
            return {
                "answer": (
                    "⚠️ The Gemini API free-tier quota is temporarily exhausted. "
                    "Please wait a minute and try again, or upgrade your API plan at "
                    "https://ai.dev/rate-limit"
                ),
                "tool_used": tool_used,
                "tool_args": tool_args,
                "data": data,
            }
        raise

    # Extract final text answer
    answer = ""
    if response:
        for part in response.candidates[0].content.parts:
            if part.text:
                answer += part.text

    return {
        "answer":    answer.strip(),
        "tool_used": tool_used,
        "tool_args": tool_args,
        "data":      data,
    }
