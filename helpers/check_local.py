"""Read-only smoke test, run with python -m helpers.check_local in orchestrator."""
import json

from app.common import config, mongo, tools

assert config.TEXT_ONLY and config.MONGODB_URI.startswith("mongodb://mongo:")
assert mongo.col("users").count_documents({}) == 3
assert mongo.col("products").count_documents({}) == 135
rows = json.loads(tools.search_products(
    "Torrentshell", max_price=160, size="M", waterproof=True, category="rain_jackets”, "
)["result"])
assert rows and "Torrentshell" in rows[0]["name"] and rows[0]["price"] == 149, rows
print("Local search passed:", rows[0]["name"], rows[0]["price"])
