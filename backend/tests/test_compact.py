import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from google.genai import types
from app.agents import compact
from app.common import config, context


class CompactTests(unittest.IsolatedAsyncioTestCase):
    def test_lookup_constraints_and_ambiguous_requests(self):
        args = compact.filters("Find a waterproof rain jacket in size M under $160. Include the product name and price.")
        self.assertEqual(args["category"], "rain_jackets")
        self.assertEqual(args["size"], "M")
        self.assertLess(args["max_price"], 160)
        self.assertTrue(args["waterproof"])
        boots = compact.filters("I need waterproof hiking boots under $150, size 10, preferably sustainable brands")
        self.assertEqual(boots["size"], "10")
        self.assertTrue(boots["eco_friendly"])
        self.assertIsNone(compact.filters("Find me trekking poles and a base layer under $200 total"))
        self.assertIsNone(compact.filters("Remember my hiking boot size is 9"))
        self.assertIsNone(compact.filters("Compare those two"))

    async def test_single_rank_call_only_for_qwen_and_catalog_names_only(self):
        profile, product = AsyncMock(), AsyncMock()
        profile.run_async.return_value = '{"brands":["Cotopaxi"]}'
        product.run_async.return_value = json.dumps([{"name":name,"price":price,"rating":4.5,"attributes":{"waterproof":True},"description":"For hiking."}
                                                     for name,price in [("A",119),("B",99),("C",149)]])
        ctx = SimpleNamespace(user_content=types.Content(parts=[types.Part(text="User ID: user001\nUser message: What's the best rain jacket for a weekend backpacking trip?")]))
        callback = compact.planner(profile, product)
        with patch.object(config,"COMPACT_QWEN",True), patch.object(compact.GatewayClient,"acompletion",new_callable=AsyncMock) as rank:
            rank.return_value.choices=[SimpleNamespace(message=SimpleNamespace(content="2,2,9,1"))]
            token=context.model_override.set("mara-nova")
            try:
                self.assertIsNone(await callback(ctx))
            finally:
                context.model_override.reset(token)
            reply = (await callback(ctx)).parts[0].text
            self.assertIn("B",reply)
            self.assertIn("$99.00", reply)
            self.assertNotIn("$119.00",reply)
            self.assertNotIn("$149.00",reply)
            profile.run_async.assert_awaited_once()
            product.run_async.assert_awaited_once()
            rank.assert_awaited_once()
            self.assertIsNone(rank.await_args.kwargs["tools"])
