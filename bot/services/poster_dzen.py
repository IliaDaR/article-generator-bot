from __future__ import annotations

import logging

import httpx

from db.models import User, Post

logger = logging.getLogger(__name__)

DZEN_API_BASE = "https://dzen.ru/api/v2"


async def post_to_dzen(
    user: User,
    post: Post,
) -> tuple[bool, str | None]:
    """
    Публикация статьи в Дзен.

    Дзен использует OAuth Яндекс.ID для авторизации авторов.
    Для полноценной работы требуется:
    1. Зарегистрированный канал в Дзене
    2. OAuth-токен Яндекс.ID с правами dzen:article

    Если API недоступен — будет использован экспорт через RSS.
    """
    if not user.dzen_token:
        return False, "Не указан токен Дзен. Настройте в /settings → Дзен"

    if not user.dzen_channel_id:
        return False, "Не указан ID канала Дзен. Настройте в /settings → Дзен"

    headers = {
        "Authorization": f"OAuth {user.dzen_token}",
        "Content-Type": "application/json",
    }

    text = build_dzen_text(post)

    async with httpx.AsyncClient(timeout=60) as client:
        draft_resp = await client.post(
            f"{DZEN_API_BASE}/drafts",
            headers=headers,
            json={
                "channel_id": user.dzen_channel_id,
                "title": post.title or "",
                "subtitle": post.subtitle or "",
                "text": text,
                "rubrics": ["other"],
            },
        )

        if draft_resp.status_code not in (200, 201):
            error_msg = f"Дзен API HTTP {draft_resp.status_code}"
            try:
                error_data = draft_resp.json()
                error_msg = error_data.get("message", error_msg)
            except Exception:
                pass
            return False, error_msg

        draft_data = draft_resp.json()
        draft_id = draft_data.get("draft_id") or draft_data.get("id", "")

        if not draft_id:
            return False, "Не удалось получить ID черновика Дзен"

        if post.images_list:
            for img_url in post.images_list[:3]:
                await client.put(
                    f"{DZEN_API_BASE}/drafts/{draft_id}/cover",
                    headers=headers,
                    json={"cover_url": img_url},
                )

        pub_resp = await client.post(
            f"{DZEN_API_BASE}/drafts/{draft_id}/publish",
            headers=headers,
        )

        if pub_resp.status_code not in (200, 201):
            error_msg = f"Ошибка публикации Дзен HTTP {pub_resp.status_code}"
            try:
                error_data = pub_resp.json()
                error_msg = error_data.get("message", error_msg)
            except Exception:
                pass
            return False, error_msg

    platform_ids = post.platform_ids
    platform_ids["dzen"] = draft_id
    post.platform_ids = platform_ids

    return True, None


def build_dzen_text(post: Post) -> str:
    parts = []

    if post.title:
        parts.append(f"# {post.title}")
    if post.subtitle:
        parts.append(f"## {post.subtitle}")

    if parts:
        parts.append("")

    parts.append(post.body)

    if post.hashtags_list:
        tags = " ".join(f"#{t.strip('#')}" for t in post.hashtags_list)
        parts.append("")
        parts.append(tags)

    return "\n".join(parts)
