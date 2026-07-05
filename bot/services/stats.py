from __future__ import annotations

import logging

import httpx

from db.models import User, Post

logger = logging.getLogger(__name__)


async def collect_stats_tg(
    bot_token: str, channel_id: str, message_id: int
) -> dict | None:
    """Для Telegram-каналов статистика через Bot API недоступна напрямую.
    Возвращает факт наличия поста (есть/нет)."""
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                f"https://api.telegram.org/bot{bot_token}/getChat?chat_id={channel_id}"
            )
            if resp.status_code == 200:
                return {"members": resp.json().get("result", {}).get(
                    "member_count", 0
                )}
    except Exception:
        pass
    return None


async def collect_stats_vk(
    access_token: str, owner_id: str, post_id: int
) -> dict | None:
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                "https://api.vk.com/method/wall.getById",
                params={
                    "access_token": access_token,
                    "posts": f"{owner_id}_{post_id}",
                    "v": "5.199",
                },
            )
            data = resp.json()
            post_data = (data.get("response", {}).get("items") or [{}])[0]
            return {
                "views": post_data.get("views", {}).get("count", 0) if isinstance(
                    post_data.get("views"), dict
                ) else 0,
                "likes": post_data.get("likes", {}).get("count", 0) if isinstance(
                    post_data.get("likes"), dict
                ) else 0,
                "reposts": post_data.get("reposts", {}).get("count", 0) if isinstance(
                    post_data.get("reposts"), dict
                ) else 0,
            }
    except Exception as e:
        logger.warning(f"VK stats failed: {e}")
        return None


async def collect_all_stats(user: User, post: Post) -> dict:
    stats = {"views": 0, "likes": 0, "reposts": 0}

    platform_ids = post.platform_ids or {}
    try:
        platform_ids = post.platform_ids
    except Exception:
        platform_ids = {}

    if "tg" in platform_ids:
        pass  # TG не даёт статистику постам

    if "vk" in platform_ids and user.vk_token:
        vk_stats = await collect_stats_vk(
            user.vk_token,
            f"-{user.vk_group_id}",
            platform_ids["vk"],
        )
        if vk_stats:
            stats["views"] += vk_stats.get("views", 0)
            stats["likes"] += vk_stats.get("likes", 0)
            stats["reposts"] += vk_stats.get("reposts", 0)

    return stats
