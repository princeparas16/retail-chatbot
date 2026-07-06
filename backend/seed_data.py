"""
seed_data.py
Run this once to populate MongoDB with dummy retail inventory data.
Usage: python seed_data.py
"""

from pymongo import MongoClient
from datetime import datetime, timedelta
import random

# ── Connection ──────────────────────────────────────────────────────────────
client = MongoClient("mongodb://localhost:27017/")
db = client["retail_db"]
collection = db["inventory"]

# ── Stores ───────────────────────────────────────────────────────────────────
STORES = [
    {"store_id": "S001", "store_name": "Downtown Flagship",  "store_city": "New York"},
    {"store_id": "S002", "store_name": "Westside Mall",      "store_city": "Los Angeles"},
    {"store_id": "S003", "store_name": "Lakeside Outlet",    "store_city": "Chicago"},
    {"store_id": "S004", "store_name": "Midtown Central",    "store_city": "Houston"},
    {"store_id": "S005", "store_name": "Harbor View Store",  "store_city": "Seattle"},
]

# ── Product Catalog ───────────────────────────────────────────────────────────
PRODUCTS = [
    # Apparel
    {"product_id": "P001", "product_name": "Blue Denim Jeans",        "category": "Apparel",      "base_price": 49.99,  "reorder_level": 20},
    {"product_id": "P002", "product_name": "White Cotton T-Shirt",    "category": "Apparel",      "base_price": 19.99,  "reorder_level": 30},
    {"product_id": "P003", "product_name": "Black Hoodie",            "category": "Apparel",      "base_price": 39.99,  "reorder_level": 15},
    {"product_id": "P004", "product_name": "Summer Floral Dress",     "category": "Apparel",      "base_price": 59.99,  "reorder_level": 10},
    {"product_id": "P005", "product_name": "Slim Fit Chinos",         "category": "Apparel",      "base_price": 44.99,  "reorder_level": 20},
    # Electronics
    {"product_id": "P006", "product_name": "Wireless Earbuds",        "category": "Electronics",  "base_price": 89.99,  "reorder_level": 10},
    {"product_id": "P007", "product_name": "Bluetooth Speaker",       "category": "Electronics",  "base_price": 59.99,  "reorder_level": 8},
    {"product_id": "P008", "product_name": "USB-C Charging Hub",      "category": "Electronics",  "base_price": 34.99,  "reorder_level": 15},
    {"product_id": "P009", "product_name": "Smart Watch",             "category": "Electronics",  "base_price": 199.99, "reorder_level": 5},
    {"product_id": "P010", "product_name": "Portable Power Bank",     "category": "Electronics",  "base_price": 29.99,  "reorder_level": 20},
    # Footwear
    {"product_id": "P011", "product_name": "Running Sneakers",        "category": "Footwear",     "base_price": 79.99,  "reorder_level": 12},
    {"product_id": "P012", "product_name": "Leather Oxford Shoes",    "category": "Footwear",     "base_price": 119.99, "reorder_level": 8},
    {"product_id": "P013", "product_name": "Casual Slip-Ons",         "category": "Footwear",     "base_price": 39.99,  "reorder_level": 15},
    {"product_id": "P014", "product_name": "Hiking Boots",            "category": "Footwear",     "base_price": 139.99, "reorder_level": 6},
    {"product_id": "P015", "product_name": "Sports Sandals",          "category": "Footwear",     "base_price": 29.99,  "reorder_level": 10},
    # Groceries
    {"product_id": "P016", "product_name": "Organic Olive Oil (1L)",  "category": "Groceries",    "base_price": 12.99,  "reorder_level": 50},
    {"product_id": "P017", "product_name": "Whole Grain Bread",       "category": "Groceries",    "base_price": 4.49,   "reorder_level": 80},
    {"product_id": "P018", "product_name": "Free-Range Eggs (12pk)",  "category": "Groceries",    "base_price": 6.99,   "reorder_level": 100},
    {"product_id": "P019", "product_name": "Greek Yogurt (500g)",     "category": "Groceries",    "base_price": 3.99,   "reorder_level": 60},
    {"product_id": "P020", "product_name": "Cold Brew Coffee (6pk)",  "category": "Groceries",    "base_price": 14.99,  "reorder_level": 40},
    # Home & Kitchen
    {"product_id": "P021", "product_name": "Non-Stick Frying Pan",    "category": "Home & Kitchen","base_price": 34.99,  "reorder_level": 10},
    {"product_id": "P022", "product_name": "Stainless Steel Kettle",  "category": "Home & Kitchen","base_price": 44.99,  "reorder_level": 8},
    {"product_id": "P023", "product_name": "Bamboo Cutting Board",    "category": "Home & Kitchen","base_price": 19.99,  "reorder_level": 12},
    {"product_id": "P024", "product_name": "French Press Coffee Maker","category": "Home & Kitchen","base_price": 29.99, "reorder_level": 10},
    {"product_id": "P025", "product_name": "Ceramic Dinner Set (4pc)","category": "Home & Kitchen","base_price": 59.99,  "reorder_level": 6},
    # Sports
    {"product_id": "P026", "product_name": "Yoga Mat",                "category": "Sports",       "base_price": 24.99,  "reorder_level": 15},
    {"product_id": "P027", "product_name": "Resistance Bands Set",    "category": "Sports",       "base_price": 19.99,  "reorder_level": 20},
    {"product_id": "P028", "product_name": "Dumbbells (5kg Pair)",    "category": "Sports",       "base_price": 39.99,  "reorder_level": 10},
    {"product_id": "P029", "product_name": "Water Bottle (1L)",       "category": "Sports",       "base_price": 14.99,  "reorder_level": 25},
    {"product_id": "P030", "product_name": "Jump Rope",               "category": "Sports",       "base_price": 9.99,   "reorder_level": 20},
]

def generate_inventory():
    """Create one inventory record per store-product combination."""
    records = []
    base_date = datetime(2026, 7, 1)

    for store in STORES:
        for product in PRODUCTS:
            # Randomise quantity — sometimes below reorder level to simulate low-stock
            qty_range = (
                (0, product["reorder_level"] - 1)   # low stock  (20% chance)
                if random.random() < 0.2
                else (product["reorder_level"], product["reorder_level"] * 8)
            )
            quantity = random.randint(*qty_range)

            # Small price variation per store (±10%)
            price = round(product["base_price"] * random.uniform(0.90, 1.10), 2)

            # Random last_updated within the past 30 days
            days_ago = random.randint(0, 30)
            last_updated = base_date - timedelta(days=days_ago)

            records.append({
                "store_id":     store["store_id"],
                "store_name":   store["store_name"],
                "store_city":   store["store_city"],
                "product_id":   product["product_id"],
                "product_name": product["product_name"],
                "category":     product["category"],
                "quantity":     quantity,
                "price":        price,
                "reorder_level":product["reorder_level"],
                "last_updated": last_updated,
            })

    return records

def main():
    print("🌱  Seeding retail inventory data...")

    # Drop existing data
    collection.drop()
    print("   ✓  Cleared existing inventory collection")

    # Insert records
    records = generate_inventory()
    result = collection.insert_many(records)
    print(f"   ✓  Inserted {len(result.inserted_ids)} records across {len(STORES)} stores and {len(PRODUCTS)} products")

    # Create indexes for fast queries
    collection.create_index("store_id")
    collection.create_index("category")
    collection.create_index("product_id")
    collection.create_index([("product_name", "text"), ("category", "text")])
    print("   ✓  Created indexes (store_id, category, product_id, text)")

    # Quick summary
    print("\n📊  Summary by store:")
    for store in STORES:
        count = collection.count_documents({"store_id": store["store_id"]})
        low   = collection.count_documents({
            "store_id": store["store_id"],
            "$expr": {"$lte": ["$quantity", "$reorder_level"]}
        })
        print(f"   {store['store_id']} — {store['store_name']:25s} | {count} SKUs | {low} low-stock")

    print("\n✅  Done! Database: retail_db  |  Collection: inventory")

if __name__ == "__main__":
    main()
