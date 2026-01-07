from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.llm.providers import build_gemini, build_groq, build_openrouter
from app.llm.router import LLMRouter
from app.llm.schemas import ChatRequest, ChatResponse
from app.settings import get_settings

router = APIRouter()

settings = get_settings()
llm_router = LLMRouter(
    [
        ("gemini", build_gemini()),
        ("groq", build_groq()),
        ("openrouter", build_openrouter()),
    ],
    default_timeout_s=settings.default_timeout_s,
    max_retries_per_provider=settings.max_retries_per_provider,
)


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    try:
        result = await llm_router.generate(
            message=request.message,
            system_prompt=request.system_prompt,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            timeout_s=request.timeout_s,
            request_id=request.request_id,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail="All LLM providers failed") from exc

    return ChatResponse(
        reply=result.reply,
        provider=result.provider,
        model=result.model,
        request_id=result.request_id,
        latency_ms=result.latency_ms,
        usage=result.usage,
    )
