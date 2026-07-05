from __future__ import annotations

import asyncio
import logging
import random
from datetime import datetime, time, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from db.models import User
from db.storage import SessionFactory, Storage

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler(timezone="Europe/Moscow")

# Хранилище callback-функции для уведомлений в чат
_notify_callback = None


def set_notify_callback(cb):
    global _notify_callback
    _notify_callback = cb


async def _notify(telegram_id: int, text: str):
    if _notify_callback:
        await _notify_callback(telegram_id, text)


def _random_time(start_str: str, end_str: str) -> tuple[int, int]:
    start = time.fromisoformat(start_str)
    end = time.fromisoformat(end_str)

    total_minutes = (end.hour - start.hour) * 60 + (end.minute - start.minute)
    if total_minutes <= 0:
        return start.hour, start.minute

    rand_minutes = random.randint(0, total_minutes)
    hour = start.hour + rand_minutes // 60
    minute = rand_minutes % 60
    return hour, minute


async def check_and_generate():
    """Проверяет всех пользователей и генерирует посты по расписанию."""
    async with SessionFactory() as session:
        storage = Storage(session)

        from sqlalchemy import select
        users = list((await session.execute(select(User))).scalars().all())

        for user in users:
            try:
                platform_configs = []
                if "tg" in user.platforms_list:
                    platform_configs.append("tg")
                if "vk" in user.platforms_list:
                    platform_configs.append("vk")
                if "dzen" in user.platforms_list:
                    platform_configs.append("dzen")

                if not platform_configs:
                    continue

                llm = user.get_active_llm()
                if not llm:
                    continue

                topics = await storage.get_topics(user.id)
                if not topics:
                    continue

                now = datetime.now()
                current_time = now.time()
                start_time = time.fromisoformat(user.schedule_start)
                end_time = time.fromisoformat(user.schedule_end)

                if not (start_time <= current_time <= end_time):
                    continue

                posts_today = await storage.count_posts_today(user.id)
                if posts_today >= user.posts_per_day:
                    continue

                topic = random.choice(topics)

                from services.generator import generate_article
                post, error = await generate_article(storage, user, topic.name)

                if error:
                    await _notify(user.telegram_id, f"Ошибка генерации: {error}")
                    continue

                if user.preview_enabled:
                    await storage.update_post(post.id, status="pending_preview")
                    await _notify(
                        user.telegram_id,
                        f"📝 Новый пост сгенерирован!\n"
                        f"Тема: {topic.name}\n"
                        f"Заголовок: {post.title}\n\n"
                        f"Подтвердите в /queue или отредактируйте.",
                    )
                else:
                    from services.hasher import check_duplicate, save_embedding
                    is_dup, sim = await check_duplicate(
                        storage, user.id, post.title + post.body
                    )
                    if is_dup:
                        await storage.update_post(post.id, status="rejected",
                            error_message=f"Дубликат (сходство {sim:.0%})")
                        await _notify(
                            user.telegram_id,
                            f"Пост пропущен: дубликат (сходство {sim:.0%})",
                        )
                        continue

                    await save_embedding(storage, user.id, post.id, post.title + post.body)
                    await _post_to_platforms(storage, user, post)

                await storage.commit()

            except Exception as e:
                logger.exception(f"Scheduler error for user {user.telegram_id}: {e}")


async def _post_to_platforms(storage: Storage, user: User, post):
    successes = []
    errors = []
    platform_ids = {}

    if "tg" in user.platforms_list:
        from services.images import search_images
        from services.poster_tg import post_to_telegram
        from config import config

        if not user.telegram_channel_id:
            errors.append("Telegram: не указан канал в настройках")
        else:
            images = post.images_list
            if not images:
                topic = post.topic.name if post.topic else user.default_style
                images = await search_images(user, topic, count=1)
                if images:
                    await storage.update_post(post.id, images_list=images)

            ok, err = await post_to_telegram(user, post, user.telegram_channel_id, config.BOT_TOKEN)
            if ok:
                successes.append("Telegram")
                platform_ids.update(post.platform_ids)
            else:
                errors.append(f"Telegram: {err}")

    if "vk" in user.platforms_list:
        from services.poster_vk import post_to_vk

        if not post.images_list and "tg" not in user.platforms_list:
            from services.images import search_images
            topic = post.topic.name if post.topic else user.default_style
            images = await search_images(user, topic, count=1)
            if images:
                await storage.update_post(post.id, images_list=images)

        ok, err = await post_to_vk(user, post)
        if ok:
            successes.append("VK")
            platform_ids.update(post.platform_ids)
        else:
            errors.append(f"VK: {err}")

    if "dzen" in user.platforms_list:
        from services.poster_dzen import post_to_dzen

        ok, err = await post_to_dzen(user, post)
        if ok:
            successes.append("Дзен")
            platform_ids.update(post.platform_ids)
        else:
            errors.append(f"Дзен: {err}")

    if successes:
        await storage.update_post(
            post.id,
            status="posted",
            posted_at=datetime.utcnow(),
            platform_post_ids=post.platform_ids,
        )
    elif errors:
        await storage.update_post(
            post.id,
            status="failed",
            error_message="; ".join(errors),
        )

    msg = ""
    if successes:
        msg += f"Опубликовано в: {', '.join(successes)}\n"
    if errors:
        msg += f"Ошибки: {'; '.join(errors)}"

    if msg:
        await _notify(user.telegram_id, msg.strip())


def start_scheduler():
    if not scheduler.running:
        scheduler.start()

    scheduler.add_job(
        check_and_generate,
        CronTrigger(minute="*/15"),
        id="check_posts",
        replace_existing=True,
        max_instances=1,
    )

    logger.info("Scheduler started")


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
