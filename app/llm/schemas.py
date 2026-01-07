from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., description="User message")
    system_prompt: Optional[str] = Field(default=None, description="Optional system prompt")
    temperature: Optional[float] = Field(default=None, description="Override temperature")
    max_tokens: Optional[int] = Field(default=None, description="Override max tokens")
    timeout_s: Optional[float] = Field(default=None, description="Per-attempt timeout in seconds")
    request_id: Optional[str] = Field(default=None, description="Optional external request id")


class ChatResponse(BaseModel):
    reply: str
    provider: str
    model: str
    request_id: str
    latency_ms: int
    usage: Dict[str, Any] = Field(default_factory=dict)
