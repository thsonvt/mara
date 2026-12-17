"""Bound CPU Qwen work on direct gear searches. Keep real A2A calls and tool audits."""
from __future__ import annotations

import json
import math
import re

import anyio
from google.genai import types

from ..common import config, context, tools
from ..common.model import GatewayClient

_CATEGORIES = (
    "rain_jackets", "hiking_boots", "base_layers", "trekking_poles", "backpacks",
    "down_jackets", "fleece_jackets", "hiking_pants", "trail_shoes", "approach_shoes",
    "softshell_jackets", "trail_shorts", "sandals", "headlamps", "socks", "sleeping_bags",
)


def filters(question: str) -> dict | None:
    q = question.lower()
    if re.search(r"\b(remember|save|update|compare|instead|without|except|not|cheaper|between|over|total)\b", q):
        return None
    categories = [c for c in _CATEGORIES if re.search(r"\b" + c.replace("_", " ").removesuffix("s") + r"s?\b", q)]
    if len(categories) != 1:
        return None
    category = categories[0]
    args = {"category": category, "query": category.replace("_", " ").removesuffix("s")}
    size = re.search(r"\bsize\s+(\d+(?:\.\d+)?|xxl|xl|xs|s|m|l)\b", q)
    price = re.search(r"\b(under|below|up to|at most)\s*\$?\s*(\d+(?:\.\d+)?)\b", q)
    if ("size" in q and not size) or ("$" in q and not price):
        return None
    if size:
        args["size"] = size[1].upper()
    if price:
        limit = float(price[2])
        args["max_price"] = math.nextafter(limit, 0) if price[1] in ("under", "below") else limit
    if "waterproof" in q or category == "rain_jackets":
        args["waterproof"] = True
    if re.search(r"\b(eco[- ]friendly|sustainable)\b", q):
        args["eco_friendly"] = True
    return args


def _text(ctx):
    parts = ctx.user_content.parts if ctx.user_content else []
    return (parts[0].text or "") if parts and len(parts) == 1 else ""


def _reply(text):
    return types.Content(role="model", parts=[types.Part(text=text)])


def _enabled():
    return config.COMPACT_QWEN and not context.model_override.get()


async def specialist(callback_context):
    if not _enabled():
        return None
    request = _text(callback_context)
    if callback_context.agent_name == "ProfileAgent" and re.fullmatch(r"mara-profile [a-zA-Z0-9_-]{1,50}", request):
        uid = request.split()[1]
        profile = json.loads((await anyio.to_thread.run_sync(tools.get_user_profile, uid))["result"])
        memory = json.loads((await anyio.to_thread.run_sync(tools.get_user_memory, uid))["result"])
        return _reply(json.dumps({"brands": profile.get("preferences", {}).get("brands", []),
                                  "facts": memory.get("facts", [])[:3]}))
    if callback_context.agent_name == "ProductAgent" and request.startswith("mara-search "):
        args = filters(request.removeprefix("mara-search "))
        if args:
            result = await anyio.to_thread.run_sync(lambda: tools.search_products(**args))
            return _reply(result["result"])
    return None


def planner(profile, product):
    async def lookup(callback_context):
        if not _enabled():
            return None
        match = re.fullmatch(r"User ID: ([a-zA-Z0-9_-]{1,50})\nUser message: (.{1,320})", _text(callback_context))
        if not match or not filters(match[2]):
            return None
        preferences = await profile.run_async(args={"request": "mara-profile " + match[1]}, tool_context=callback_context)
        raw = await product.run_async(args={"request": "mara-search " + match[2]}, tool_context=callback_context)
        rows = json.loads(raw)
        if not isinstance(rows, list):
            raise TypeError("Catalog search failed")
        if not rows:
            return _reply("I couldn't find a match in the catalog. Try a different size or budget.")
        choices = [f"{i}. {r['name']} ${r['price']:.2f} {r['rating']}/5" for i, r in enumerate(rows, 1)]
        prompt = ("Rank these products for this shopper. Return only comma-separated item numbers, best first.\n"
                  + match[2] + "\n" + preferences[:240] + "\n" + "\n".join(choices))
        result = await GatewayClient().acompletion(
            model=config.LLM_MODEL, tools=None, api_base=config.LLM_BASE_URL, api_key=config.LLM_API_KEY,
            messages=[{"role": "user", "content": prompt}], max_tokens=12, temperature=0, timeout=55, num_retries=0,
        )
        ranking = result.choices[0].message.content or ""
        order = dict.fromkeys(int(n) - 1 for n in re.findall(r"\b[1-5]\b", ranking) if int(n) <= len(rows))
        count = 1 if re.search(r"\b(best|one|single)\b", match[2], re.IGNORECASE) else 3
        picks = [rows[i] for i in (list(order) or range(len(rows)))][:count]
        return _reply("\n\n".join(f"**{p['name']}** — ${p['price']:.2f}\n\n{p['description']}" for p in picks))
    return lookup
