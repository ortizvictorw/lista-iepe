from __future__ import annotations

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI

from app.settings import get_settings


def build_gemini() -> ChatGoogleGenerativeAI:
    settings = get_settings()
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key,
        temperature=settings.default_temperature,
    )


def build_groq() -> ChatGroq:
    settings = get_settings()
    return ChatGroq(
        model=settings.groq_model,
        groq_api_key=settings.groq_api_key,
        temperature=settings.default_temperature,
    )


def build_openrouter() -> ChatOpenAI:
    settings = get_settings()
    default_headers = {}
    if settings.openrouter_http_referer:
        default_headers["HTTP-Referer"] = settings.openrouter_http_referer
    if settings.openrouter_title:
        default_headers["X-Title"] = settings.openrouter_title

    return ChatOpenAI(
        model=settings.openrouter_model,
        openai_api_key=settings.openrouter_api_key,
        base_url=settings.openrouter_base_url,
        default_headers=default_headers or None,
        temperature=settings.default_temperature,
    )
