from __future__ import annotations

import json
import logging
import re
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

import httpx

from db.models import User, Post, GenerationLog
from db.storage import Storage
from templates.prompts import build_prompt, build_edit_prompt, build_hashtag_prompt

logger = logging.getLogger(__name__)


class LLMError(Exception):
    pass


class BaseLLM(ABC):
    @abstractmethod
    async def generate(self, prompt: str, model: str, api_key: str, **kwargs) -> str:
        ...


class OpenAIProvider(BaseLLM):
    async def generate(self, prompt: str, model: str, api_key: str, **kwargs) -> str:
        base_url = kwargs.get("base_url", "https://api.openai.com/v1")
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model or "gpt-4o-mini",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                },
            )
            data = resp.json()
            if resp.status_code != 200:
                raise LLMError(
                    data.get("error", {}).get("message", f"HTTP {resp.status_code}")
                )
            return data["choices"][0]["message"]["content"]


class AnthropicProvider(BaseLLM):
    async def generate(self, prompt: str, model: str, api_key: str, **kwargs) -> str:
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model or "claude-3-haiku-20240307",
                    "max_tokens": 4000,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            data = resp.json()
            if resp.status_code != 200:
                raise LLMError(
                    data.get("error", {}).get("message", f"HTTP {resp.status_code}")
                )
            return data["content"][0]["text"]


class YandexGPTProvider(BaseLLM):
    async def generate(self, prompt: str, model: str, api_key: str, **kwargs) -> str:
        folder_id = kwargs.get("folder_id", "")
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(
                "https://llm.api.cloud.yandex.net/foundationModels/v1/completion",
                headers={
                    "Authorization": f"Api-Key {api_key}",
                    "x-folder-id": folder_id,
                },
                json={
                    "modelUri": model or f"gpt://{folder_id}/yandexgpt/latest",
                    "completionOptions": {"temperature": 0.7, "maxTokens": 4000},
                    "messages": [{"role": "user", "text": prompt}],
                },
            )
            data = resp.json()
            if resp.status_code != 200:
                raise LLMError(
                    data.get("errorMessage", f"HTTP {resp.status_code}")
                )
            return data["result"]["alternatives"][0]["message"]["text"]


class OllamaProvider(BaseLLM):
    async def generate(self, prompt: str, model: str, api_key: str, **kwargs) -> str:
        base_url = kwargs.get("base_url", "http://localhost:11434")
        async with httpx.AsyncClient(timeout=300) as client:
            resp = await client.post(
                f"{base_url}/api/generate",
                json={
                    "model": model or "llama3",
                    "prompt": prompt,
                    "stream": False,
                },
            )
            data = resp.json()
            if resp.status_code != 200:
                raise LLMError(data.get("error", f"HTTP {resp.status_code}"))
            return data.get("response", "")


LLM_PROVIDERS = {
    "openai": OpenAIProvider(),
    "anthropic": AnthropicProvider(),
    "yandex": YandexGPTProvider(),
    "ollama": OllamaProvider(),
}


def extract_json(text: str) -> dict:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    match = re.search(r'\{[\s\S]*\}', text)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    return {}


async def generate_article(
    storage: Storage,
    user: User,
    topic: str,
    style: str | None = None,
    tone: str | None = None,
    format_: str | None = None,
    custom_instructions: str = "",
) -> tuple[Post, str | None]:
    llm_config = user.get_active_llm()
    if not llm_config:
        return None, "Не настроен ни один LLM-провайдер. Зайдите в /settings → LLM"

    provider_name = llm_config.get("provider", "openai")
    provider = LLM_PROVIDERS.get(provider_name)
    if not provider:
        return None, f"Неизвестный провайдер: {provider_name}"

    style = style or user.default_style
    tone = tone or user.default_tone
    format_ = format_ or user.default_format

    ad_text = ""
    if user.ad_enabled:
        recent_count = await storage.count_posts_recent(user.id, days=30)
        if recent_count > 0 and recent_count % user.ad_interval == 0:
            ad_text = user.ad_text or ""

    prompt = build_prompt(topic, style, tone, format_, custom_instructions, ad_text)

    try:
        raw = await provider.generate(
            prompt,
            model=llm_config.get("model", ""),
            api_key=llm_config.get("api_key", ""),
            base_url=llm_config.get("base_url", "https://api.openai.com/v1"),
            folder_id=llm_config.get("folder_id", ""),
        )
    except LLMError as e:
        await storage.add_log(
            user_id=user.id,
            provider=provider_name,
            model=llm_config.get("model", ""),
            prompt_sent=prompt,
            success=False,
            error=str(e),
        )
        return None, f"Ошибка генерации: {e}"

    await storage.add_log(
        user_id=user.id,
        provider=provider_name,
        model=llm_config.get("model", ""),
        prompt_sent=prompt,
        response_raw=raw[:5000],
        tokens_used=len(raw.split()),
        success=True,
    )

    data = extract_json(raw)
    title = data.get("title", "")
    subtitle = data.get("subtitle", "")
    body = data.get("body", "")
    hashtags = data.get("hashtags", [])

    if not body:
        body = raw
        title = body.split("\n")[0] if "\n" in body else body[:100]
        hashtags = [topic.strip().lower().replace(" ", "_")]

    post = await storage.create_post(
        user_id=user.id,
        title=title,
        subtitle=subtitle,
        body=body,
        hashtags_list=hashtags,
        style=style,
        tone=tone,
        format=format_,
        status="draft",
    )
    return post, None


async def edit_article_body(
    user: User, original_body: str, edit_instruction: str
) -> str | None:
    llm_config = user.get_active_llm()
    if not llm_config:
        return None

    provider = LLM_PROVIDERS.get(llm_config.get("provider", "openai"))
    if not provider:
        return None

    prompt = build_edit_prompt(original_body, edit_instruction)

    try:
        raw = await provider.generate(
            prompt,
            model=llm_config.get("model", ""),
            api_key=llm_config.get("api_key", ""),
            base_url=llm_config.get("base_url", "https://api.openai.com/v1"),
            folder_id=llm_config.get("folder_id", ""),
        )
        return raw.strip()
    except Exception:
        return None


async def generate_hashtags(
    user: User, topic: str, body: str
) -> list[str]:
    llm_config = user.get_active_llm()
    if not llm_config:
        return [topic.strip().lower().replace(" ", "_")]

    provider = LLM_PROVIDERS.get(llm_config.get("provider", "openai"))
    if not provider:
        return [topic.strip().lower().replace(" ", "_")]

    prompt = build_hashtag_prompt(topic, body)

    try:
        raw = await provider.generate(
            prompt,
            model=llm_config.get("model", ""),
            api_key=llm_config.get("api_key", ""),
            base_url=llm_config.get("base_url", "https://api.openai.com/v1"),
            folder_id=llm_config.get("folder_id", ""),
        )
        data = extract_json(raw)
        return data.get("hashtags", [topic.strip().lower().replace(" ", "_")])
    except Exception:
        return [topic.strip().lower().replace(" ", "_")]
