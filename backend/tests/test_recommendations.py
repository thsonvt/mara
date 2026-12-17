import json
import unittest

from app.services.orchestrator import _recommended_names


class RecommendationTests(unittest.TestCase):
    def test_priced_bundle_uses_ordered_model_tokens_and_deduplicates_picks(self):
        rows = [
            {"brand": "REI Co-op", "name": "REI Co-op Traverse 9.5 Trekking Poles", "price": 89.95},
            {"brand": "Black Diamond", "name": "Black Diamond Trail Cork Trekking Poles", "price": 79.95},
            {"brand": "Smartwool", "name": "Smartwool Merino 150 Base Layer Long Sleeve", "price": 99.95},
            {"brand": "REI Co-op", "name": "REI Co-op Merino Wool Base Layer Quarter Zip", "price": 89.95},
            {"brand": "The North Face", "name": "The North Face Warm Poly Crew Neck Base Layer", "price": 59},
        ]
        search = {"tool_name": "search_products", "output": json.dumps(rows)}
        reply = ("Black Diamond Trail Cork Poles ($79.95) + REI Co-op Merino Quarter Zip ($89.95) = $179.90\n"
                 "Black Diamond Trail Cork Poles ($79.95) + Smartwool Merino 150 ($99.95)\n"
                 "Black Diamond Poles ($79.95) + North Face Poly Crew ($59.00)")
        self.assertEqual(_recommended_names(reply, [search, search]),
                         [rows[i]["name"] for i in (1, 3, 2, 4)])
        for invalid in ("$89.95", "Black Diamond ($79.95)", "Black Diamond Poles ($79.95)",
                        "Smartwool 150 Merino ($99.95)", "Smartwool Merino 150 ($79.95)",
                        "North Face Poly Crew", "North Face Poly Unknown ($59.00)"):
            self.assertEqual(_recommended_names(invalid, [search]), [])
        duplicate = {"brand": "Smartwool", "name": "Smartwool Merino 150 Crew", "price": 99.95}
        ambiguous = {"tool_name": "search_products", "output": json.dumps([duplicate])}
        self.assertEqual(_recommended_names("Smartwool Merino 150 ($99.95)", [search, ambiguous]), [])

    def test_short_product_names_use_verified_catalog_names_in_first_mention_order(self):
        rows = [
            {"brand": "Columbia", "name": "Columbia Watertight II Jacket"},
            {"brand": "REI Co-op", "name": "REI Co-op Rainier Rain Jacket"},
            {"brand": "Cotopaxi", "name": "Cotopaxi Cielo Rain Jacket"},
            {"brand": "Salomon", "name": "Salomon X Ultra 4 GTX Hiking Boot"},
        ]
        search = {"tool_name": "search_products", "output": json.dumps(rows)}
        reply = ("**Cotopaxi Cielo** ($135), **Columbia Watertight II** ($79.95), "
                 "**REI CO‑OP Rainier** ($129). Also Salomon X Ultra 4 GTX. "
                 "Cotopaxi Cielo Rain Jacket is my favorite.")
        self.assertEqual(_recommended_names(reply, [search, search]),
                         [rows[i]["name"] for i in (2, 0, 1, 3)])
        self.assertEqual(_recommended_names("REI Co-op, Columbia, Cielo, Salomon X Ultra 4, "
                                            "Patagonia Torrentshell 3L, Cotopaxi Cielo Pro", [search]), [])

    def test_ambiguous_abbreviation_across_searches_requires_the_full_name(self):
        names = ["Cotopaxi Cielo Rain Jacket", "Cotopaxi Cielo Fleece Jacket"]
        calls = [{"tool_name": "search_products", "output": json.dumps([
            {"brand": "Cotopaxi", "name": name}
        ])} for name in names]
        self.assertEqual(_recommended_names("Cotopaxi Cielo", calls), [])
        self.assertEqual(_recommended_names(names[0], calls), [names[0]])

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
