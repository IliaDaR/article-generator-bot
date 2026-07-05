from __future__ import annotations

import logging
from typing import Optional

import httpx

from db.models import User, Post

logger = logging.getLogger(__name__)


async def post_to_telegram(
    user: User,
    post: Post,
    channel_id: str,
    bot_token: str,
) -> tuple[bool, str | None]:
    text = build_post_text(post)

    async with httpx.AsyncClient(timeout=60) as client:
        result_ids = {}

        if post.images_list:
            media = []
            for i, img_url in enumerate(post.images_list[:10]):
                caption = text if i == 0 else ""
                media.append({
                    "type": "photo",
                    "media": img_url,
                    "caption": caption,
                    "parse_mode": "HTML",
                })
                if len(media) >= 10:
                    break

            if len(media) == 1:
                resp = await client.post(
                    f"https://api.telegram.org/bot{bot_token}/sendPhoto",
                    json={
                        "chat_id": channel_id,
                        "photo": media[0]["media"],
                        "caption": media[0]["caption"],
                        "parse_mode": "HTML",
                    },
                )
            else:
                resp = await client.post(
                    f"https://api.telegram.org/bot{bot_token}/sendMediaGroup",
                    json={"chat_id": channel_id, "media": media},
                )

            data = resp.json()
            if resp.status_code == 200:
                if isinstance(data.get("result"), list):
                    result_ids["tg"] = data["result"][0].get("message_id")
                else:
                    result_ids["tg"] = data["result"].get("message_id", 0)
            else:
                return False, data.get("description", f"HTTP {resp.status_code}")
        else:
            resp = await client.post(
                f"https://api.telegram.org/bot{bot_token}/sendMessage",
                json={
                    "chat_id": channel_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": False,
                },
            )
            data = resp.json()
            if resp.status_code == 200:
                result_ids["tg"] = data["result"].get("message_id", 0)
            else:
                return False, data.get("description", f"HTTP {resp.status_code}")

    post.platform_ids = result_ids
    return True, None


def build_post_text(post: Post) -> str:
    parts = []

    if post.title:
        parts.append(f"<b>{post.title}</b>")
    if post.subtitle:
        parts.append(f"<i>{post.subtitle}</i>")

    parts.append("")
    parts.append(post.body)

    if post.hashtags_list:
        tags = " ".join(f"#{t.strip('#')}" for t in post.hashtags_list)
        parts.append("")
        parts.append(tags)

    return "\n".join(parts)
