import json
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
from openai import AsyncOpenAI

from app.core.config import Settings


class LLMConfigError(RuntimeError):
    """Raised when the configured LLM provider is missing an API key or invalid."""


@dataclass
class LLMToolCall:
    id: str
    name: str
    arguments: dict[str, Any]
    extra_content: dict[str, Any] | None = None


@dataclass
class LLMCompletionResult:
    content: str | None = None
    tool_calls: list[LLMToolCall] = field(default_factory=list)
    finish_reason: str = "stop"


@dataclass
class LLMToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


class LLMProvider(Protocol):
    async def complete(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[LLMToolSpec],
    ) -> LLMCompletionResult: ...


class OpenAICompatibleLLMProvider:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str | None,
        timeout: float,
        temperature: float,
    ) -> None:
        self.client = AsyncOpenAI(
            api_key=api_key or "ollama",
            base_url=base_url or None,
            timeout=timeout,
        )
        self.model = model
        self.temperature = temperature

    async def complete(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[LLMToolSpec],
    ) -> LLMCompletionResult:
        openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters,
                },
            }
            for t in tools
        ]
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
        }
        if openai_tools:
            kwargs["tools"] = openai_tools
            kwargs["tool_choice"] = "auto"

        resp = await self.client.chat.completions.create(**kwargs)
        choice = resp.choices[0]
        msg = choice.message
        parsed_calls: list[LLMToolCall] = []
        if msg.tool_calls:
            for tc in msg.tool_calls:
                raw_args = tc.function.arguments or "{}"
                try:
                    args = json.loads(raw_args)
                    if not isinstance(args, dict):
                        args = {}
                except json.JSONDecodeError:
                    args = {}
                extra_content = getattr(tc, "extra_content", None)
                if (
                    extra_content is None
                    and hasattr(tc, "model_extra")
                    and isinstance(tc.model_extra, dict)
                ):
                    extra_content = tc.model_extra.get("extra_content")
                parsed_calls.append(
                    LLMToolCall(
                        id=tc.id,
                        name=tc.function.name,
                        arguments=args,
                        extra_content=extra_content if isinstance(extra_content, dict) else None,
                    )
                )
        return LLMCompletionResult(
            content=msg.content,
            tool_calls=parsed_calls,
            finish_reason=choice.finish_reason or "stop",
        )


class AnthropicLLMProvider:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str | None,
        timeout: float,
        temperature: float,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = (base_url or "https://api.anthropic.com").rstrip("/")
        self.timeout = timeout
        self.temperature = temperature

    async def complete(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[LLMToolSpec],
    ) -> LLMCompletionResult:
        system_parts: list[str] = []
        anthropic_messages: list[dict[str, Any]] = []
        for msg in messages:
            role = msg["role"]
            if role == "system":
                system_parts.append(str(msg["content"]))
            elif role == "user":
                anthropic_messages.append({"role": "user", "content": str(msg["content"])})
            elif role == "assistant":
                blocks: list[dict[str, Any]] = []
                if msg.get("content"):
                    blocks.append({"type": "text", "text": str(msg["content"])})
                for tc in msg.get("tool_calls") or []:
                    fn = tc["function"]
                    raw_args = fn.get("arguments", "{}")
                    parsed = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                    blocks.append(
                        {
                            "type": "tool_use",
                            "id": tc["id"],
                            "name": fn["name"],
                            "input": parsed,
                        }
                    )
                anthropic_messages.append({"role": "assistant", "content": blocks or ""})
            elif role == "tool":
                anthropic_messages.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": msg["tool_call_id"],
                                "content": str(msg["content"]),
                            }
                        ],
                    }
                )

        payload: dict[str, Any] = {
            "model": self.model,
            "max_tokens": 2048,
            "temperature": self.temperature,
            "system": "\n\n".join(system_parts),
            "messages": anthropic_messages,
        }
        if tools:
            payload["tools"] = [
                {
                    "name": t.name,
                    "description": t.description,
                    "input_schema": t.parameters,
                }
                for t in tools
            ]

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                f"{self.base_url}/v1/messages",
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()

        text_chunks: list[str] = []
        calls: list[LLMToolCall] = []
        for block in data.get("content", []):
            if block.get("type") == "text":
                text_chunks.append(block.get("text", ""))
            elif block.get("type") == "tool_use":
                calls.append(
                    LLMToolCall(
                        id=block["id"],
                        name=block["name"],
                        arguments=block.get("input") or {},
                    )
                )

        return LLMCompletionResult(
            content="\n".join(text_chunks).strip() or None,
            tool_calls=calls,
            finish_reason=data.get("stop_reason") or "stop",
        )


def is_llm_configured(settings: Settings) -> bool:
    provider = settings.llm_provider.strip().lower()
    if provider == "ollama":
        return bool(settings.llm_model.strip())
    if provider == "openai" and settings.llm_base_url.strip():
        return bool(settings.llm_model.strip())
    return bool(settings.llm_api_key.strip() and settings.llm_model.strip())


def get_llm_provider(settings: Settings) -> LLMProvider:
    provider = settings.llm_provider.strip().lower()
    model = settings.llm_model.strip()
    if not model:
        raise LLMConfigError("LLM_MODEL is not configured.")

    if provider == "ollama":
        base = (settings.llm_base_url or "http://localhost:11434").rstrip("/")
        if not base.endswith("/v1"):
            base = f"{base}/v1"
        return OpenAICompatibleLLMProvider(
            api_key=settings.llm_api_key or "ollama",
            model=model,
            base_url=base,
            timeout=settings.llm_timeout_seconds,
            temperature=settings.llm_temperature,
        )

    if provider == "anthropic":
        if not settings.llm_api_key.strip():
            raise LLMConfigError(
                "LLM_API_KEY is required when LLM_PROVIDER=anthropic. "
                "Configure LLM_API_KEY in .env or switch to a local Ollama endpoint."
            )
        return AnthropicLLMProvider(
            api_key=settings.llm_api_key.strip(),
            model=model,
            base_url=settings.llm_base_url.strip() or None,
            timeout=settings.llm_timeout_seconds,
            temperature=settings.llm_temperature,
        )

    if provider == "openrouter":
        if not settings.llm_api_key.strip():
            raise LLMConfigError("LLM_API_KEY is required when LLM_PROVIDER=openrouter.")
        return OpenAICompatibleLLMProvider(
            api_key=settings.llm_api_key.strip(),
            model=model,
            base_url=settings.llm_base_url.strip() or "https://openrouter.ai/api/v1",
            timeout=settings.llm_timeout_seconds,
            temperature=settings.llm_temperature,
        )

    if provider == "gemini":
        if not settings.llm_api_key.strip():
            raise LLMConfigError("LLM_API_KEY is required when LLM_PROVIDER=gemini.")
        return OpenAICompatibleLLMProvider(
            api_key=settings.llm_api_key.strip(),
            model=model,
            base_url=(
                settings.llm_base_url.strip()
                or "https://generativelanguage.googleapis.com/v1beta/openai/"
            ),
            timeout=settings.llm_timeout_seconds,
            temperature=settings.llm_temperature,
        )

    if provider in ("openai", "openai-compatible", "litellm"):
        if not settings.llm_api_key.strip() and not settings.llm_base_url.strip():
            raise LLMConfigError(
                "LLM_API_KEY is not configured. Set LLM_API_KEY in your .env file "
                "(or set LLM_PROVIDER=ollama with LLM_BASE_URL for local inference)."
            )
        return OpenAICompatibleLLMProvider(
            api_key=settings.llm_api_key.strip() or "local-key",
            model=model,
            base_url=settings.llm_base_url.strip() or None,
            timeout=settings.llm_timeout_seconds,
            temperature=settings.llm_temperature,
        )

    raise LLMConfigError(
        f"Unsupported LLM_PROVIDER '{settings.llm_provider}'. "
        "Supported: openai, gemini, anthropic, ollama, openrouter, openai-compatible."
    )
