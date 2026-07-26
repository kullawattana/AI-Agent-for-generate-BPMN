from __future__ import annotations

import os
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

LLMProvider = Literal["openai", "ollama", "openai-compatible", "nvidia-nim"]
SUPPORTED_PROVIDERS: tuple[LLMProvider, ...] = (
    "openai",
    "ollama",
    "openai-compatible",
    "nvidia-nim",
)

DEFAULT_MODELS: dict[LLMProvider, str] = {
    "openai": "gpt-4o-mini",
    "ollama": "llama3.1",
    "openai-compatible": "deepseek-chat",
    "nvidia-nim": "meta/llama-3.1-8b-instruct",
}


def create_chat_model(
    provider: LLMProvider = "openai",
    model: str | None = None,
    temperature: float = 0.2,
) -> BaseChatModel:
    """Create the configured chat model for supervisor and sub-agents."""

    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(f"Unsupported LLM provider: {provider}")

    model_name = model or DEFAULT_MODELS[provider]

    if provider == "openai":
        return ChatOpenAI(model=model_name, temperature=temperature)

    if provider == "openai-compatible":
        api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
        base_url = os.getenv("LLM_BASE_URL")
        if not api_key:
            raise RuntimeError("LLM_API_KEY is not set. Add it to your environment or .env file.")
        if not base_url:
            raise RuntimeError("LLM_BASE_URL is not set. Add it to your environment or .env file.")
        return ChatOpenAI(
            model=model_name,
            temperature=temperature,
            api_key=api_key,
            base_url=base_url,
        )

    if provider == "ollama":
        try:
            from langchain_ollama import ChatOllama
        except ImportError as exc:
            raise RuntimeError(
                "langchain-ollama is not installed. Run `pip install -r requirements.txt` "
                "after updating dependencies."
            ) from exc

        return ChatOllama(model=model_name, temperature=temperature)

    if provider == "nvidia-nim":
        try:
            from langchain_nvidia_ai_endpoints import ChatNVIDIA
        except ImportError as exc:
            raise RuntimeError(
                "langchain-nvidia-ai-endpoints is not installed. "
                "Run `pip install -r requirements.txt` after updating dependencies."
            ) from exc

        nvidia_kwargs: dict[str, Any] = {
            "model": model_name,
            "temperature": temperature,
        }
        base_url = os.getenv("NVIDIA_BASE_URL")
        if base_url:
            nvidia_kwargs["base_url"] = base_url

        return ChatNVIDIA(**nvidia_kwargs)

    raise ValueError(f"Unsupported LLM provider: {provider}")


def require_provider_config(provider: LLMProvider) -> None:
    """Fail early with a clear setup error before agents are created."""

    if provider == "openai" and not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is not set. Add it to your environment or .env file.")

    if provider == "openai-compatible":
        if not (os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")):
            raise RuntimeError("LLM_API_KEY is not set. Add it to your environment or .env file.")
        if not os.getenv("LLM_BASE_URL"):
            raise RuntimeError("LLM_BASE_URL is not set. Add it to your environment or .env file.")

    if provider == "nvidia-nim" and not (
        os.getenv("NVIDIA_API_KEY") or os.getenv("NVIDIA_BASE_URL")
    ):
        raise RuntimeError(
            "NVIDIA_API_KEY is not set. Add it for hosted NVIDIA API Catalog, "
            "or set NVIDIA_BASE_URL for a self-hosted NIM endpoint."
        )
