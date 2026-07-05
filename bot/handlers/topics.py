from __future__ import annotations

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from db.storage import Storage, SessionFactory

topics_router = Router(name="topics")


class TopicStates(StatesGroup):
    waiting_name = State()


@topics_router.callback_query(F.data == "menu:topics")
async def show_topics(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        topics = await storage.get_topics(user.id)

    if not topics:
        text = "У вас пока нет тем.\nНажмите «+ Добавить» чтобы создать тему."
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="+ Добавить тему", callback_data="topic:add")],
                [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:main")],
            ]
        )
    else:
        items = [f"{i+1}. {t.name}" for i, t in enumerate(topics)]
        text = "📝 <b>Ваши темы:</b>\n\n" + "\n".join(items) + "\n\nНажмите на тему чтобы удалить."
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                *[
                    [InlineKeyboardButton(
                        text=f"❌ {t.name[:40]}",
                        callback_data=f"topic:del:{t.id}"
                    )]
                    for t in topics
                ],
                [InlineKeyboardButton(text="+ Добавить тему", callback_data="topic:add")],
                [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:main")],
            ]
        )

    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@topics_router.callback_query(F.data == "topic:add")
async def add_topic_request(callback: CallbackQuery, state: FSMContext):
    await state.set_state(TopicStates.waiting_name)
    await callback.message.answer(
        "Введите тему (можно одну или несколько через запятую):\n"
        "<i>Например: Искусственный интеллект, Криптовалюты, Здоровый образ жизни</i>",
        parse_mode="HTML",
    )
    await callback.answer()


@topics_router.message(TopicStates.waiting_name)
async def topic_name_received(message: Message, state: FSMContext):
    names = [n.strip() for n in message.text.split(",") if n.strip()]
    if not names:
        await message.answer("Введите хотя бы одну тему.")
        return

    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(message.from_user.id)

        added = []
        for name in names:
            topic = await storage.add_topic(user.id, name)
            added.append(topic.name)

        await storage.commit()

    await state.clear()
    topics_list = "\n".join(f"• {n}" for n in added)
    await message.answer(f"Добавлены темы:\n{topics_list}\n\nМеню: /menu")


@topics_router.callback_query(F.data.startswith("topic:del:"))
async def delete_topic(callback: CallbackQuery):
    topic_id = int(callback.data.split(":")[2])

    async with SessionFactory() as session:
        storage = Storage(session)
        topic = await storage.get_topic(topic_id)
        name = topic.name if topic else "?"
        await storage.delete_topic(topic_id)
        await storage.commit()

    await callback.answer(f"Тема «{name}» удалена")

    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        topics = await storage.get_topics(user.id)

    if not topics:
        text = "Все темы удалены."
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="+ Добавить тему", callback_data="topic:add")],
                [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:main")],
            ]
        )
    else:
        items = [f"{i+1}. {t.name}" for i, t in enumerate(topics)]
        text = "📝 <b>Ваши темы:</b>\n\n" + "\n".join(items) + "\n\nНажмите на тему чтобы удалить."
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                *[
                    [InlineKeyboardButton(
                        text=f"❌ {t.name[:40]}",
                        callback_data=f"topic:del:{t.id}"
                    )]
                    for t in topics
                ],
                [InlineKeyboardButton(text="+ Добавить тему", callback_data="topic:add")],
                [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:main")],
            ]
        )

    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
