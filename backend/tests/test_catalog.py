import json
import unittest
from unittest.mock import patch

from app.services import orchestrator as api


class CatalogTests(unittest.TestCase):
    def test_gear_outside_rain_jackets_is_available_for_live_and_saved_picks(self):
        boot = {"name": "Oboz Sawtooth X Mid BDry Hiking Boot", "category": "hiking_boots",
                "brand": "Oboz", "price": 149.95, "size_options": ["10"]}
        jacket = {"name": "Cotopaxi Cielo Rain Jacket", "category": "rain_jackets"}
        with patch.object(api.mongo, "col") as col:
            col.return_value.find.return_value.sort.return_value = [jacket, boot]
            items = api.products()
            query, fields = col.return_value.find.call_args.args
            self.assertEqual(query, {})
            self.assertEqual(fields["category"], 1)
            self.assertNotIn("search_text", fields)
            self.assertEqual(fields["_id"], 0)
            api.rain_jackets()
            self.assertEqual(col.return_value.find.call_args.args[0]["category"], "rain_jackets")
        calls = [{"tool_name": "search_products", "output": json.dumps(items)}] * 3
        reply = "**Oboz Sawtooth X Mid BDry Hiking Boot** — $149.95"
        self.assertEqual(api._recommended_names(reply, calls), [boot["name"]])
        self.assertEqual(api._recommended_names(reply + " and " + jacket["name"], calls),
                         [boot["name"], jacket["name"]])
