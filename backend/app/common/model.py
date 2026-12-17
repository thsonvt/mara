"""LLM model factory.

Builds the Anthropic Claude model for ADK via LiteLLM. Works against the
Anthropic API directly or any Anthropic-compatible endpoint, authenticated with
the standard ``x-api-key`` header that LiteLLM derives from ``api_key`` — no
placeholder / ``extra_headers`` workaround is needed.

``LLM_BASE_URL`` is optional: when set, LiteLLM appends ``/v1/messages`` to it;
when unset, LiteLLM falls back to ``https://api.anthropic.com``.
"""
from __future__ import annotations

from google.adk.models.lite_llm import LiteLlm, LiteLLMClient

from . import config, context


class GatewayClient(LiteLLMClient):
    """Correlate proxy logs with the current MARA chat across A2A calls."""

    async def acompletion(self, **kwargs):
        model = context.model_override.get()
        if model:
            kwargs["model"] = f"openai/{model}"
        elif config.COMPACT_QWEN and kwargs.get("model") == "openai/mara-qwen":
            # The lab's CPU workers decode about two tokens per second per slot.
            kwargs["max_tokens"] = min(kwargs.get("max_tokens") or 192, 192)
            messages = kwargs.get("messages")
            if messages and messages[0].get("role") == "system" and isinstance(messages[0].get("content"), str):
                brief = "\nUse the required tools. Limit your reply to 60 words. Keep exact product names and prices."
                kwargs["messages"] = [{**messages[0], "content": messages[0]["content"] + brief}, *messages[1:]]
        session_id = context.get_session_id()
        if session_id:
            kwargs.setdefault("extra_body", {})["litellm_session_id"] = session_id
        return await super().acompletion(**kwargs)


def _model_string() -> str:
    """Provider-agnostic model id for LiteLLM.

    If LLM_MODEL already carries a provider prefix (e.g. "openai/gpt-4o" or
    "anthropic/claude-..."), use it as-is; otherwise treat it as an Anthropic
    model. Swapping providers becomes a pure env change.
    """
    model = config.LLM_MODEL
    return model if "/" in model else f"anthropic/{model}"


def build_model() -> LiteLlm:
    kwargs: dict = {"api_key": config.LLM_API_KEY}
    if config.LLM_BASE_URL == "http://litellm:4000/v1":
        kwargs["llm_client"] = GatewayClient()
    if config.LLM_BASE_URL:
        kwargs["api_base"] = config.LLM_BASE_URL
    return LiteLlm(model=_model_string(), **kwargs)
