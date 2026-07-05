from __future__ import annotations

from datetime import datetime, timedelta
import random

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from db.storage import Storage, SessionFactory

manual_router = Router(name="manual")


class ManualStates(StatesGroup):
    waiting_topic = State()
    waiting_style = State()
    waiting_custom = State()
    waiting_delay = State()


@manual_router.callback_query(F.data == "menu:gen_now")
async def gen_now_menu(callback: CallbackQuery, state: FSMContext):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        topics = await storage.get_topics(user.id)

    if not topics:
        await callback.message.edit_text(
            "Сначала добавьте темы в /topics",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="+ Добавить тему", callback_data="topic:add")],
                    [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:main")],
                ]
            ),
        )
        await callback.answer()
        return

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            *[
                [InlineKeyboardButton(
                    text=f"📝 {t.name[:40]}",
                    callback_data=f"gen:topic:{t.id}"
                )]
                for t in topics
            ],
            [InlineKeyboardButton(text="🎲 Случайная тема", callback_data="gen:random")],
            [InlineKeyboardButton(text="✏️ Своя тема", callback_data="gen:custom")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:main")],
        ]
    )

    await callback.message.edit_text(
        "Выберите тему для генерации:",
        reply_markup=kb,
    )
    await callback.answer()


@manual_router.callback_query(F.data.startswith("gen:topic:"))
async def gen_with_topic(callback: CallbackQuery, state: FSMContext):
    topic_id = int(callback.data.split(":")[2])
    await _start_generation(callback, state, topic_id=topic_id)


@manual_router.callback_query(F.data == "gen:random")
async def gen_random(callback: CallbackQuery, state: FSMContext):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        topics = await storage.get_topics(user.id)

    if not topics:
        await callback.answer("Нет тем")
        return

    topic = random.choice(topics)
    await callback.answer(f"Случайная тема: {topic.name}")
    await _start_generation(callback, state, topic_id=topic.id)


@manual_router.callback_query(F.data == "gen:custom")
async def gen_custom_request(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ManualStates.waiting_topic)
    await callback.message.answer("Введите тему для статьи:")
    await callback.answer()


@manual_router.message(ManualStates.waiting_topic)
async def gen_custom_execute(message: Message, state: FSMContext):
    topic_name = message.text.strip()
    if not topic_name:
        await message.answer("Введите тему.")
        return

    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(message.from_user.id)
        topic = await storage.add_topic(user.id, topic_name)
        await storage.commit()

    await state.clear()
    await _start_generation(message, state, topic_id=topic.id)


async def _start_generation(
    event: Message | CallbackQuery,
    state: FSMContext,
    topic_id: int,
):
    if isinstance(event, CallbackQuery):
        tg_id = event.from_user.id
        target = event.message
    else:
        tg_id = event.from_user.id
        target = event

    await target.answer("⏳ Генерирую статью... Это может занять 30-60 секунд.")

    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(tg_id)
        topic = await storage.get_topic(topic_id)

        if not topic:
            await target.answer("Тема не найдена.")
            if isinstance(event, CallbackQuery):
                await event.answer()
            return

        from services.generator import generate_article
        from services.images import search_images

        post, error = await generate_article(storage, user, topic.name)

        if error:
            await target.answer(f"❌ Ошибка: {error}")
            if isinstance(event, CallbackQuery):
                await event.answer()
            return

        post.topic_id = topic.id

        images = await search_images(user, topic.name, count=1)
        if images:
            post.images_list = images

        if user.preview_enabled:
            post.status = "pending_preview"
        else:
            post.status = "draft"

        await storage.commit()

    from handlers.queue import _post_preview_text, _post_actions_kb
    text = _post_preview_text(post)
    kb = _post_actions_kb(post)

    await target.answer(text, reply_markup=kb, parse_mode="HTML")
    if isinstance(event, CallbackQuery):
        await event.answer()


# ---- Отложенный пост ----

@manual_router.callback_query(F.data == "gen:delay")
async def delay_post_request(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ManualStates.waiting_delay)
    await callback.message.answer(
        "Через сколько часов опубликовать?\n"
        "Введите число (например 2 — через 2 часа):"
    )
    await callback.answer()


@manual_router.message(ManualStates.waiting_delay)
async def delay_post_set(message: Message, state: FSMContext):
    try:
        hours = float(message.text.strip())
        if hours <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Введите положительное число часов.")
        return

    data = await state.get_data()
    post_id = data.get("delay_post_id")

    if post_id:
        scheduled_time = datetime.utcnow() + timedelta(hours=hours)
        async with SessionFactory() as session:
            storage = Storage(session)
            await storage.update_post(
                post_id,
                status="scheduled",
                scheduled_for=scheduled_time,
            )
            await storage.commit()

        await message.answer(
            f"Пост запланирован на {scheduled_time.strftime('%d.%m.%Y %H:%M')} (UTC)"
        )

    await state.clear()


# ---- Статистика ----

@manual_router.callback_query(F.data == "menu:stats")
async def show_stats(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)

        posts_today = await storage.count_posts_today(user.id)
        total_posts = await storage.count_posts_recent(user.id, days=365)
        topics = await storage.get_topics(user.id)

        posts = await storage.get_posts(user.id, status="posted", limit=5)

    text = (
        "📊 <b>Статистика:</b>\n\n"
        f"Постов сегодня: {posts_today}\n"
        f"Всего постов: {total_posts}\n"
        f"Тем: {len(topics)}\n"
        f"Лимит/день: {user.posts_per_day}\n\n"
    )

    if posts:
        text += "<b>Последние посты:</b>\n"
        for p in posts[:5]:
            date_str = p.posted_at.strftime("%d.%m %H:%M") if p.posted_at else "—"
            title = (p.title or "Без заголовка")[:40]
            text += f"• {title} ({date_str})\n"

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:main")],
        ]
    )

    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


# ---- Логи ----

@manual_router.callback_query(F.data == "menu:logs")
async def show_logs(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        logs = await storage.get_logs(user.id, limit=10)

    if not logs:
        text = "Логи генераций пусты."
    else:
        items = []
        for l in logs:
            status = "✅" if l.success else "❌"
            date = l.created_at.strftime("%d.%m %H:%M")
            items.append(
                f"{status} {date} | {l.provider}/{l.model} | "
                f"{'OK' if l.success else l.error[:50]}"
            )
        text = "📜 <b>Логи генераций:</b>\n\n" + "\n".join(items)

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:main")],
        ]
    )

    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()
