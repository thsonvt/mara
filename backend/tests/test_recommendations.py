import json
import unittest

from app.services.orchestrator import _recommended_names


class RecommendationTests(unittest.TestCase):
    def test_only_named_results_once_in_reply_order(self):
        names = ["Columbia Watertight II Jacket", "Salomon Bonatti Waterproof Jacket",
                 "Cotopaxi Cielo Rain Jacket", "REI Co-op Rainier Rain Jacket"]
        search = {"tool_name": "search_products", "output": json.dumps([{"name": n} for n in names])}
        reply = ("1. **Cotopaxi Cielo Rain Jacket** $135\n"
                 "2. Columbia Watertight II Jacket $79.95\n"
                 "3. REI Co-op Rainier Rain Jacket $129\n"
                 "Columbia Watertight II Jacket is cheapest. You also like Patagonia.")
        self.assertEqual(_recommended_names(reply, [search, search]), [names[2], names[0], names[3]])
        self.assertEqual(_recommended_names("Only REI CO‑OP Rainier Rain Jacket", [search]), [names[3]])
        self.assertEqual(_recommended_names("No matches", [search]), [])

    def test_ignore_unverified_names_and_invalid_results(self):
        calls = [
            {"tool_name": "get_user_memory", "output": '[{"name":"Jacket"}]'},
            {"tool_name": "search_products", "output": '{"error":"unavailable"}'},
            {"tool_name": "search_products", "output": "invalid"},
        ]
        self.assertEqual(_recommended_names("Jacket", calls), [])
