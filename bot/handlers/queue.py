from __future__ import annotations

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from db.storage import Storage, SessionFactory

queue_router = Router(name="queue")


class QueueStates(StatesGroup):
    waiting_edit = State()
    waiting_custom_instructions = State()


STATUS_EMOJI = {
    "draft": "📝",
    "pending_preview": "👁",
    "scheduled": "⏳",
    "posted": "✅",
    "failed": "❌",
    "rejected": "🚫",
}


@queue_router.callback_query(F.data == "menu:queue")
async def show_queue(callback: CallbackQuery):
    await _render_queue(callback, status_filter=None, page=0)


async def _render_queue(event: Message | CallbackQuery, status_filter: str | None, page: int):
    if isinstance(event, CallbackQuery):
        tg_id = event.from_user.id
        target = event.message
    else:
        tg_id = event.from_user.id
        target = event

    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(tg_id)
        posts = await storage.get_posts(user.id, status=status_filter, limit=10, offset=page * 10)

    if not posts:
        text = "Очередь постов пуста."
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🚀 Сгенерировать сейчас", callback_data="menu:gen_now")],
                [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:main")],
            ]
        )
    else:
        items = []
        for i, p in enumerate(posts):
            emoji = STATUS_EMOJI.get(p.status, "❓")
            title = (p.title or "Без заголовка")[:50]
            date_str = p.posted_at.strftime("%d.%m %H:%M") if p.posted_at else (
                p.scheduled_for.strftime("%d.%m %H:%M") if p.scheduled_for else ""
            )
            items.append(f"{emoji} <b>{i+1}.</b> {title} <i>{date_str}</i>")

        text = "📋 <b>Очередь постов:</b>\n\n" + "\n".join(items) + "\n\nВыберите пост:"

        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                *[
                    [
                        InlineKeyboardButton(
                            text=f"{i+1}. {(p.title or 'Без заголовка')[:30]}",
                            callback_data=f"q:view:{p.id}"
                        )
                    ]
                    for i, p in enumerate(posts)
                ],
                [
                    InlineKeyboardButton(text="📝 Draft", callback_data="q:filter:draft"),
                    InlineKeyboardButton(text="👁 Preview", callback_data="q:filter:pending_preview"),
                ],
                [
                    InlineKeyboardButton(text="✅ Posted", callback_data="q:filter:posted"),
                    InlineKeyboardButton(text="❌ Failed", callback_data="q:filter:failed"),
                ],
                [
                    InlineKeyboardButton(text="🔄 Все", callback_data="menu:queue"),
                    InlineKeyboardButton(text="◀️ Назад", callback_data="menu:main"),
                ],
            ]
        )

    if isinstance(event, CallbackQuery):
        await target.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await event.answer()
    else:
        await target.answer(text, reply_markup=kb, parse_mode="HTML")


@queue_router.callback_query(F.data.startswith("q:filter:"))
async def filter_queue(callback: CallbackQuery):
    status = callback.data.split(":")[2]
    await _render_queue(callback, status_filter=status, page=0)


@queue_router.callback_query(F.data.startswith("q:view:"))
async def view_post(callback: CallbackQuery):
    post_id = int(callback.data.split(":")[2])

    async with SessionFactory() as session:
        storage = Storage(session)
        post = await storage.get_post(post_id)

    if not post:
        await callback.answer("Пост не найден")
        return

    text = _post_preview_text(post)
    kb = _post_actions_kb(post)

    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@queue_router.callback_query(F.data.startswith("q:approve:"))
async def approve_post(callback: CallbackQuery):
    post_id = int(callback.data.split(":")[2])

    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        post = await storage.get_post(post_id)

        if not post:
            await callback.answer("Пост не найден")
            return

        platforms = user.platforms_list
        successes = []
        errors = []

        if post.format == "short":
            pass

        from services.hasher import check_duplicate, save_embedding
        is_dup, sim = await check_duplicate(storage, user.id, post.title + post.body)
        if is_dup:
            await storage.update_post(post.id, status="rejected",
                error_message=f"Дубликат (сходство {sim:.0%})")
            await storage.commit()
            await callback.message.edit_text(
                f"🚫 Пост отклонён: дубликат (сходство {sim:.0%})",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[[InlineKeyboardButton(text="◀️ К очереди", callback_data="menu:queue")]]
                ),
                parse_mode="HTML",
            )
            await callback.answer()
            return

        await save_embedding(storage, user.id, post.id, post.title + post.body)

        if "tg" in platforms:
            from services.images import search_images
            from services.poster_tg import post_to_telegram
            from config import config

            if not user.telegram_channel_id:
                errors.append("Telegram: не указан канал в настройках")
            else:
                if not post.images_list:
                    topic = post.topic.name if post.topic else "статья"
                    images = await search_images(user, topic, count=1)
                    if images:
                        post.images_list = images
                        await storage.update_post(post.id, images_list=images)

                ok, err = await post_to_telegram(user, post, user.telegram_channel_id, config.BOT_TOKEN)
                if ok:
                    successes.append("Telegram")
                else:
                    errors.append(f"Telegram: {err}")

        if "vk" in platforms:
            from services.poster_vk import post_to_vk

            ok, err = await post_to_vk(user, post)
            if ok:
                successes.append("VK")
            else:
                errors.append(f"VK: {err}")

        if "dzen" in platforms:
            from services.poster_dzen import post_to_dzen

            ok, err = await post_to_dzen(user, post)
            if ok:
                successes.append("Дзен")
            else:
                errors.append(f"Дзен: {err}")

        if successes:
            await storage.update_post(
                post.id,
                status="posted",
                platform_post_ids=post.platform_ids,
            )
        elif errors:
            await storage.update_post(
                post.id,
                status="failed",
                error_message="; ".join(errors),
            )

        await storage.commit()

    msg = ""
    if successes:
        msg += f"✅ Опубликовано: {', '.join(successes)}\n"
    if errors:
        msg += f"❌ Ошибки: {'; '.join(errors)}"

    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="◀️ К очереди", callback_data="menu:queue")]]
    )
    await callback.message.edit_text(msg, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@queue_router.callback_query(F.data.startswith("q:edit:"))
async def edit_post_request(callback: CallbackQuery, state: FSMContext):
    post_id = int(callback.data.split(":")[2])
    await state.update_data(edit_post_id=post_id)
    await state.set_state(QueueStates.waiting_edit)
    await callback.message.answer(
        "Напишите что нужно изменить в тексте:\n"
        "<i>Например: «сделай более официально», «добавь статистику», «сократи в 2 раза»</i>",
        parse_mode="HTML",
    )
    await callback.answer()


@queue_router.message(QueueStates.waiting_edit)
async def edit_post_apply(message: Message, state: FSMContext):
    data = await state.get_data()
    post_id = data["edit_post_id"]
    instruction = message.text

    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(message.from_user.id)
        post = await storage.get_post(post_id)

        if not post:
            await message.answer("Пост не найден")
            await state.clear()
            return

        from services.generator import edit_article_body
        new_body = await edit_article_body(user, post.body, instruction)

        if new_body:
            await storage.update_post(post.id, body=new_body)
            await storage.commit()
            await state.clear()
            await message.answer(
                f"✅ Текст обновлён!\n\n{new_body[:1000]}...",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(text="◀️ Назад к посту", callback_data=f"q:view:{post.id}")],
                    ]
                ),
            )
        else:
            await message.answer("Не удалось отредактировать. Проверьте настройки LLM.")
            await state.clear()


@queue_router.callback_query(F.data.startswith("q:reject:"))
async def reject_post(callback: CallbackQuery):
    post_id = int(callback.data.split(":")[2])

    async with SessionFactory() as session:
        storage = Storage(session)
        await storage.update_post(post_id, status="rejected")
        await storage.commit()

    await callback.answer("Пост отклонён")

    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="◀️ К очереди", callback_data="menu:queue")]]
    )
    await callback.message.edit_text("🚫 Пост отклонён.", reply_markup=kb)


@queue_router.callback_query(F.data.startswith("q:regenerate:"))
async def regenerate_post(callback: CallbackQuery):
    post_id = int(callback.data.split(":")[2])

    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        post = await storage.get_post(post_id)

        if not post or not post.topic:
            await callback.answer("Нет темы для генерации")
            return

        topic_name = post.topic.name

    await callback.message.edit_text(
        f"🔄 Перегенерация поста на тему: {topic_name}...",
    )

    async with SessionFactory() as session:
        storage = Storage(session)

        from services.generator import generate_article
        new_post, error = await generate_article(
            storage, user, topic_name,
            post.style, post.tone, post.format,
        )

        if error:
            await callback.message.edit_text(f"❌ Ошибка: {error}")
            await callback.answer()
            return

        await storage.update_post(
            post_id,
            title=new_post.title,
            subtitle=new_post.subtitle,
            body=new_post.body,
            hashtags=new_post.hashtags,
            status="draft",
        )
        await storage.delete_post(new_post.id)
        await storage.commit()

    await callback.answer("Пост перегенерирован")
    await view_post(callback)


@queue_router.callback_query(F.data.startswith("q:delete:"))
async def delete_post(callback: CallbackQuery):
    post_id = int(callback.data.split(":")[2])

    async with SessionFactory() as session:
        storage = Storage(session)
        await storage.delete_post(post_id)
        await storage.commit()

    await callback.answer("Пост удалён")
    await _render_queue(callback, status_filter=None, page=0)


def _post_preview_text(post) -> str:
    emoji = STATUS_EMOJI.get(post.status, "❓")
    parts = [
        f"{emoji} <b>{post.title or 'Без заголовка'}</b>",
        "",
    ]
    if post.subtitle:
        parts.append(f"<i>{post.subtitle}</i>")
        parts.append("")

    body = post.body[:1500]
    if len(post.body) > 1500:
        body += "..."
    parts.append(body)

    if post.hashtags_list:
        parts.append("")
        tags = " ".join(f"<code>#{t.strip('#')}</code>" for t in post.hashtags_list)
        parts.append(tags)

    parts.append("")
    parts.append(f"Стиль: {post.style} | Тон: {post.tone} | Формат: {post.format}")
    parts.append(f"Статус: {post.status}")

    if post.images_list:
        parts.append(f"🖼 Изображений: {len(post.images_list)}")
    if post.error_message:
        parts.append(f"⚠️ Ошибка: {post.error_message[:200]}")

    return "\n".join(parts)


def _post_actions_kb(post) -> InlineKeyboardMarkup:
    buttons = []

    if post.status in ("draft", "pending_preview"):
        buttons.append([
            InlineKeyboardButton(text="✅ Опубликовать", callback_data=f"q:approve:{post.id}"),
            InlineKeyboardButton(text="🚫 Отклонить", callback_data=f"q:reject:{post.id}"),
        ])
        buttons.append([
            InlineKeyboardButton(text="✏️ Редактировать", callback_data=f"q:edit:{post.id}"),
            InlineKeyboardButton(text="🔄 Перегенерировать", callback_data=f"q:regenerate:{post.id}"),
        ])

    if post.status == "failed":
        buttons.append([
            InlineKeyboardButton(text="🔄 Попробовать снова", callback_data=f"q:approve:{post.id}"),
        ])

    buttons.append([
        InlineKeyboardButton(text="🗑 Удалить", callback_data=f"q:delete:{post.id}"),
    ])
    buttons.append([
        InlineKeyboardButton(text="◀️ К очереди", callback_data="menu:queue"),
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def _get_post_images(post) -> list:
    return post.images_list
