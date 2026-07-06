from pymongo import MongoClient
from typing import Optional
import os
import json
from bson import json_util

# ── MongoDB connection ────────────────────────────────────────────────────────
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
client = MongoClient(MONGO_URI)
db = client["retail_db"]
col = db["inventory"]

# ── Helpers ───────────────────────────────────────────────────────────────────

def _clean(docs: list) -> list:
    """Remove MongoDB _id field and convert datetime to string for JSON."""
    cleaned = []
    for d in docs:
        d.pop("_id", None)
        if "last_updated" in d and hasattr(d["last_updated"], "isoformat"):
            d["last_updated"] = d["last_updated"].isoformat()
        cleaned.append(d)
    return cleaned


# ── Generic Query Execution Tool ──────────────────────────────────────────────

def execute_query(
    method: str,
    query_json: str,
    sort_json: Optional[str] = None,
    limit: int = 50
) -> dict:
    """
    Execute a raw MongoDB query on the inventory collection.
    
    Args:
        method: The query method: 'find' or 'aggregate'.
        query_json: JSON string of the query filter dict (for find) or pipeline list (for aggregate).
        sort_json: Optional JSON string of the sort criteria (only for find, e.g. '{"store_id": 1}').
        limit: Max docs to return (only for find, default 50).
    """
    try:
        # Load parameters using BSON json_util for full BSON compatibility
        query_data = json_util.loads(query_json) if query_json else ({} if method == 'find' else [])
        
        if method == "find":
            cursor = col.find(query_data)
            
            # Apply sorting if provided
            if sort_json:
                sort_data = json_util.loads(sort_json)
                if isinstance(sort_data, dict):
                    # Convert dict to list of tuples for pymongo sort, e.g. [("store_id", 1)]
                    sort_list = list(sort_data.items())
                    cursor = cursor.sort(sort_list)
            
            # Apply limit
            if limit:
                cursor = cursor.limit(limit)
                
            docs = list(cursor)
            return {
                "method": "find",
                "count": len(docs),
                "records": _clean(docs)
            }
            
        elif method == "aggregate":
            if not isinstance(query_data, list):
                return {"error": "Aggregation query_json must be a JSON array (list of stages)."}
            
            results = list(col.aggregate(query_data))
            return {
                "method": "aggregate",
                "count": len(results),
                "records": _clean(results)
            }
            
        else:
            return {"error": f"Unsupported method: {method}. Must be 'find' or 'aggregate'."}
            
    except Exception as e:
        return {
            "error": f"Failed to execute MongoDB query: {str(e)}",
            "attempted_query": query_json
        }


# ── Tool dispatcher (for compatibility with orchestrator) ─────────────────────

def execute_tool(name: str, args: dict) -> dict:
    """Dispatch raw query executor tool."""
    if name != "execute_query":
        return {"error": f"Unknown tool: {name}. Only 'execute_query' is supported."}
    return execute_query(**args)

