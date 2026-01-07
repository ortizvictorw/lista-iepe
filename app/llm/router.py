# app/llm/router.py
from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_core.language_models.chat_models import BaseChatModel


# ---------- Result schema (what your FastAPI layer can return) ----------


@dataclass
class LLMResult:
    reply: str
    provider: str
    model: str
    request_id: str
    latency_ms: int
    usage: Dict[str, Any]


# ---------- Router ----------


class LLMRouter:
    """
    Simple multi-provider router with deterministic fallback order:
    Gemini -> Groq -> OpenRouter

    - Retries per provider (default 1)
    - Per-attempt timeout
    - Fallback on rate-limit (429), timeout, transient 5xx/network errors
    """

    def __init__(
        self,
        providers: List[
            Tuple[str, BaseChatModel]
        ],  # [("gemini", llm), ("groq", llm), ("openrouter", llm)]
        *,
        default_timeout_s: float = 20.0,
        max_retries_per_provider: int = 1,
    ) -> None:
        if not providers:
            raise ValueError("providers must not be empty")

        self.providers = providers
        self.default_timeout_s = float(default_timeout_s)
        self.max_retries_per_provider = int(max_retries_per_provider)

    async def generate(
        self,
        *,
        message: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        timeout_s: Optional[float] = None,
        request_id: Optional[str] = None,
    ) -> LLMResult:
        req_id = request_id or str(uuid.uuid4())
        timeout = float(timeout_s or self.default_timeout_s)

        messages: List[BaseMessage] = []
        if system_prompt:
            messages.append(SystemMessage(content=system_prompt))
        messages.append(HumanMessage(content=message))

        last_error: Optional[BaseException] = None

        for provider_name, llm in self.providers:
            # Best-effort per-request overrides; if unsupported by the model wrapper, it will be ignored.
            llm_for_call = self._with_overrides(
                llm, temperature=temperature, max_tokens=max_tokens
            )

            for attempt in range(1, self.max_retries_per_provider + 1):
                started = time.perf_counter()
                try:
                    ai_msg = await self._ainvoke_with_timeout(
                        llm_for_call,
                        messages,
                        timeout_s=timeout,
                    )
                    latency_ms = int((time.perf_counter() - started) * 1000)

                    reply_text = getattr(ai_msg, "content", None)
                    if not isinstance(reply_text, str):
                        reply_text = str(ai_msg)

                    usage = self._extract_usage(ai_msg)
                    model = self._extract_model_name(llm_for_call)

                    return LLMResult(
                        reply=reply_text,
                        provider=provider_name,
                        model=model,
                        request_id=req_id,
                        latency_ms=latency_ms,
                        usage=usage,
                    )

                except Exception as e:
                    last_error = e
                    # Decide whether to retry same provider or fall back.
                    decision = self._classify_error(e)

                    if decision == "retry" and attempt < self.max_retries_per_provider:
                        continue  # retry same provider
                    if decision in ("fallback", "retry"):  # fallback after retries
                        break  # move to next provider
                    # "fatal": do not continue to next provider (e.g., programming error)
                    raise

        # If we got here, all providers failed.
        raise RuntimeError(
            f"All LLM providers failed. Last error: {last_error!r}"
        ) from last_error

    # ---------- Internals ----------

    async def _ainvoke_with_timeout(
        self,
        llm: BaseChatModel,
        messages: List[BaseMessage],
        *,
        timeout_s: float,
    ):
        """
        Prefer native async; otherwise run sync invoke in a thread.
        """
        coro = None
        if hasattr(llm, "ainvoke"):
            coro = llm.ainvoke(messages)
        else:
            # Fallback: sync call in a thread (keeps FastAPI responsive)
            coro = asyncio.to_thread(llm.invoke, messages)

        return await asyncio.wait_for(coro, timeout=timeout_s)

    def _with_overrides(
        self,
        llm: BaseChatModel,
        *,
        temperature: Optional[float],
        max_tokens: Optional[int],
    ) -> BaseChatModel:
        """
        LangChain chat models commonly support `.bind(...)` to override params per call.
        If bind is unavailable, returns the original instance.
        """
        kwargs: Dict[str, Any] = {}
        if temperature is not None:
            kwargs["temperature"] = float(temperature)
        if max_tokens is not None:
            # Some wrappers expect `max_output_tokens` (Gemini) vs `max_tokens` (OpenAI-style).
            # We pass both; unsupported keys are typically ignored by the wrapper.
            kwargs["max_tokens"] = int(max_tokens)
            kwargs["max_output_tokens"] = int(max_tokens)

        if not kwargs:
            return llm

        if hasattr(llm, "bind"):
            try:
                return llm.bind(**kwargs)
            except Exception:
                # If a wrapper rejects keys strictly, don't fail routing—just use base model.
                return llm

        return llm

    def _extract_usage(self, ai_msg: Any) -> Dict[str, Any]:
        """
        Usage extraction varies by provider. We keep it best-effort.
        """
        usage: Dict[str, Any] = {}

        # Some providers attach usage under response_metadata
        resp_meta = getattr(ai_msg, "response_metadata", None)
        if isinstance(resp_meta, dict):
            # Common keys: "usage", "token_usage", etc.
            if isinstance(resp_meta.get("usage"), dict):
                usage.update(resp_meta["usage"])
            if isinstance(resp_meta.get("token_usage"), dict):
                usage.update(resp_meta["token_usage"])

        # Some attach under usage_metadata
        usage_meta = getattr(ai_msg, "usage_metadata", None)
        if isinstance(usage_meta, dict):
            usage.update(usage_meta)

        return usage

    def _extract_model_name(self, llm: BaseChatModel) -> str:
        """
        Different wrappers store model name under different attributes.
        """
        for attr in ("model", "model_name", "model_id"):
            val = getattr(llm, attr, None)
            if isinstance(val, str) and val.strip():
                return val
        return llm.__class__.__name__

    def _classify_error(self, e: Exception) -> str:
        """
        Returns one of: "retry" | "fallback" | "fatal"
        - retry: transient issue, try same provider again
        - fallback: move to next provider
        - fatal: programmer/config error that shouldn't be masked
        """
        # Timeout: fallback
        if isinstance(e, asyncio.TimeoutError):
            return "fallback"

        msg = (str(e) or "").lower()

        # Rate limit: fallback immediately
        if "429" in msg or "rate limit" in msg or "ratelimit" in msg:
            return "fallback"

        # Transient network / upstream errors: retry then fallback
        transient_markers = [
            "timeout",
            "timed out",
            "temporarily unavailable",
            "service unavailable",
            "bad gateway",
            "gateway timeout",
            "connection reset",
            "connection aborted",
            "connection error",
            "server error",
            "502",
            "503",
            "504",
            "5xx",
        ]
        if any(m in msg for m in transient_markers):
            return "retry"

        # Auth / permission problems: fallback (maybe other providers still work)
        auth_markers = [
            "401",
            "403",
            "unauthorized",
            "forbidden",
            "api key",
            "invalid key",
            "permission",
        ]
        if any(m in msg for m in auth_markers):
            return "fallback"

        # Everything else: treat as fatal (surface bug early)
        return "fatal"
