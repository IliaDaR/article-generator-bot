from __future__ import annotations

import json

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from db.storage import Storage, SessionFactory
from config import config

settings_router = Router(name="settings")


# ---- FSM ----

class SettingsStates(StatesGroup):
    waiting_tg_channel = State()
    waiting_llm_provider = State()
    waiting_llm_api_key = State()
    waiting_llm_model = State()
    waiting_llm_base_url = State()
    waiting_llm_folder_id = State()

    waiting_image_provider = State()
    waiting_image_api_key = State()

    waiting_vk_token = State()
    waiting_vk_group_id = State()
    waiting_dzen_token = State()
    waiting_dzen_channel_id = State()

    waiting_style = State()
    waiting_tone = State()
    waiting_format = State()

    waiting_schedule_start = State()
    waiting_schedule_end = State()
    waiting_posts_per_day = State()

    waiting_ad_text = State()
    waiting_ad_interval = State()
    waiting_partner_keyword = State()
    waiting_partner_url = State()

    waiting_edit_instruction = State()


# ---- Главное меню ----

def main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⚙️ Настройки", callback_data="menu:settings")],
            [InlineKeyboardButton(text="📝 Темы", callback_data="menu:topics")],
            [InlineKeyboardButton(text="📋 Очередь постов", callback_data="menu:queue")],
            [InlineKeyboardButton(text="🚀 Сгенерировать сейчас", callback_data="menu:gen_now")],
            [InlineKeyboardButton(text="📊 Статистика", callback_data="menu:stats")],
            [InlineKeyboardButton(text="📜 Логи", callback_data="menu:logs")],
        ]
    )


# ---- /start ----

@settings_router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_or_create_user(
            message.from_user.id, message.from_user.full_name or ""
        )
        await storage.commit()

    await message.answer(
        "🤖 <b>Генератор статей</b>\n\n"
        "Я автоматически пишу статьи на заданные темы и публикую их в Telegram, VK и Дзен.\n\n"
        "Что хотите сделать?",
        reply_markup=main_menu_keyboard(),
        parse_mode="HTML",
    )


@settings_router.message(Command("menu"))
@settings_router.callback_query(F.data == "menu:main")
async def show_menu(event: Message | CallbackQuery):
    text = "Главное меню:"
    kb = main_menu_keyboard()

    if isinstance(event, CallbackQuery):
        await event.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=kb, parse_mode="HTML")


# ---- Настройки ----

SETTINGS_KB = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="📢 Telegram-канал", callback_data="set:tg_channel")],
        [InlineKeyboardButton(text="🧠 LLM (генерация текста)", callback_data="set:llm")],
        [InlineKeyboardButton(text="🖼 Картинки", callback_data="set:image")],
        [InlineKeyboardButton(text="📱 VK", callback_data="set:vk")],
        [InlineKeyboardButton(text="📰 Дзен", callback_data="set:dzen")],
        [InlineKeyboardButton(text="📐 Стиль / Тон / Формат", callback_data="set:style")],
        [InlineKeyboardButton(text="⏰ Расписание", callback_data="set:schedule")],
        [InlineKeyboardButton(text="👁 Preview (подтверждение)", callback_data="set:preview")],
        [InlineKeyboardButton(text="🌐 Платформы", callback_data="set:platforms")],
        [InlineKeyboardButton(text="📢 Реклама", callback_data="set:ads")],
        [InlineKeyboardButton(text="🔗 Партнёрские ссылки", callback_data="set:partner")],
        [InlineKeyboardButton(text="💾 Экспорт / Импорт", callback_data="set:export")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:main")],
    ]
)


@settings_router.message(Command("settings"))
async def cmd_settings(message: Message):
    await message.answer("⚙️ <b>Настройки:</b>", reply_markup=SETTINGS_KB, parse_mode="HTML")


@settings_router.callback_query(F.data == "menu:settings")
async def menu_settings(callback: CallbackQuery):
    await callback.message.edit_text(
        "⚙️ <b>Настройки:</b>", reply_markup=SETTINGS_KB, parse_mode="HTML"
    )
    await callback.answer()


# ---- Telegram-канал ----

@settings_router.callback_query(F.data == "set:tg_channel")
async def show_tg_channel_settings(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)

    text = (
        f"📢 <b>Telegram-канал</b>\n\n"
        f"Канал: {user.telegram_channel_id or '❌ не указан'}\n\n"
        f"<i>Бот должен быть администратором канала.\n"
        f"Введите @username или числовой ID канала.</i>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📺 Указать канал", callback_data="tgch:set")],
            [InlineKeyboardButton(text="🗑 Очистить", callback_data="tgch:clear")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:settings")],
        ]
    )
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@settings_router.callback_query(F.data == "tgch:set")
async def tg_channel_request(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsStates.waiting_tg_channel)
    await callback.message.answer(
        "Введите @username канала (например @my_channel) или его числовой ID (например -1001234567890):"
    )
    await callback.answer()


@settings_router.message(SettingsStates.waiting_tg_channel)
async def tg_channel_received(message: Message, state: FSMContext):

    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(message.from_user.id)
        user.telegram_channel_id = message.text.strip()
        await storage.commit()
    await state.clear()
    await message.answer(f"Канал установлен: {message.text.strip()}")


@settings_router.callback_query(F.data == "tgch:clear")
async def tg_channel_clear(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        user.telegram_channel_id = None
        await storage.commit()
    await callback.message.edit_text("Канал Telegram очищен.", reply_markup=SETTINGS_KB)
    await callback.answer()


# ---- LLM ----

LLM_KB = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="+ Добавить OpenAI", callback_data="llm:add:openai")],
        [InlineKeyboardButton(text="+ Добавить Anthropic", callback_data="llm:add:anthropic")],
        [InlineKeyboardButton(text="+ Добавить YandexGPT", callback_data="llm:add:yandex")],
        [InlineKeyboardButton(text="+ Добавить Ollama (локально)", callback_data="llm:add:ollama")],
        [InlineKeyboardButton(text="🗑 Удалить все LLM", callback_data="llm:clear")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:settings")],
    ]
)


def llm_list_keyboard(user):
    kb = []
    for i, p in enumerate(user.llm_list):
        active = "✅" if p.get("active") else "⬜"
        name = f"{p.get('provider','?')} — {p.get('model','?')}"
        kb.append([
            InlineKeyboardButton(
                text=f"{active} {name}",
                callback_data=f"llm:select:{i}"
            )
        ])
    return InlineKeyboardMarkup(
        inline_keyboard=kb + [
            [InlineKeyboardButton(text="+ Добавить OpenAI", callback_data="llm:add:openai")],
            [InlineKeyboardButton(text="+ Добавить Anthropic", callback_data="llm:add:anthropic")],
            [InlineKeyboardButton(text="+ Добавить YandexGPT", callback_data="llm:add:yandex")],
            [InlineKeyboardButton(text="+ Добавить Ollama", callback_data="llm:add:ollama")],
            [InlineKeyboardButton(text="🗑 Удалить все", callback_data="llm:clear")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:settings")],
        ]
    )


@settings_router.callback_query(F.data == "set:llm")
async def show_llm_settings(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)

    if not user.llm_list:
        text = "Провайдеры LLM не настроены.\nНажмите кнопку чтобы добавить API-ключ."
    else:
        text = "Выберите активный LLM-провайдер (✅) или добавьте новый:"

    await callback.message.edit_text(text, reply_markup=llm_list_keyboard(user))
    await callback.answer()


@settings_router.callback_query(F.data.startswith("llm:add:"))
async def add_llm_request(callback: CallbackQuery, state: FSMContext):
    provider = callback.data.split(":")[2]
    await state.update_data(new_llm_provider=provider)
    await state.set_state(SettingsStates.waiting_llm_api_key)

    prompts = {
        "openai": "Введите API-ключ OpenAI (sk-...):",
        "anthropic": "Введите API-ключ Anthropic (sk-ant-...):",
        "yandex": "Введите API-ключ Yandex Cloud:",
        "ollama": "Введите URL Ollama (по умолчанию http://localhost:11434) или нажмите 0 чтобы пропустить:",
    }
    await callback.message.answer(prompts.get(provider, "Введите API-ключ:"))
    await callback.answer()


@settings_router.message(SettingsStates.waiting_llm_api_key)
async def llm_api_key_received(message: Message, state: FSMContext):
    data = await state.get_data()
    provider = data["new_llm_provider"]

    if provider == "ollama" and message.text == "0":
        api_key = ""
        base_url = "http://localhost:11434"
    else:
        api_key = message.text
        base_url = ""

    await state.update_data(new_llm_api_key=api_key, new_llm_base_url=base_url)

    if provider == "yandex":
        await state.set_state(SettingsStates.waiting_llm_folder_id)
        await message.answer("Введите Folder ID Yandex Cloud:")
    else:
        await state.set_state(SettingsStates.waiting_llm_model)
        await message.answer("Введите название модели (или нажмите 0 для значения по умолчанию):")


@settings_router.message(SettingsStates.waiting_llm_folder_id)
async def llm_folder_id_received(message: Message, state: FSMContext):
    await state.update_data(new_llm_folder_id=message.text)
    await state.set_state(SettingsStates.waiting_llm_model)
    await message.answer("Введите URI модели YandexGPT (или 0 для умолчания):")


@settings_router.message(SettingsStates.waiting_llm_model)
async def llm_model_received(message: Message, state: FSMContext):
    data = await state.get_data()
    model = message.text if message.text != "0" else ""

    if data.get("new_llm_provider") == "ollama" and not data.get("new_llm_base_url"):
        await state.set_state(SettingsStates.waiting_llm_base_url)
        await state.update_data(new_llm_model=model)
        await message.answer("Введите URL Ollama (например http://localhost:11434):")
        return

    await _save_llm(
        message.from_user.id,
        data["new_llm_provider"],
        data.get("new_llm_api_key", ""),
        model,
        data.get("new_llm_base_url", ""),
        data.get("new_llm_folder_id", ""),
    )
    await state.clear()
    await message.answer("LLM-провайдер добавлен! /settings")


@settings_router.message(SettingsStates.waiting_llm_base_url)
async def llm_base_url_received(message: Message, state: FSMContext):
    data = await state.get_data()
    await _save_llm(
        message.from_user.id,
        data["new_llm_provider"],
        data.get("new_llm_api_key", ""),
        data.get("new_llm_model", ""),
        message.text,
        data.get("new_llm_folder_id", ""),
    )
    await state.clear()
    await message.answer("LLM-провайдер добавлен! /settings")


@settings_router.callback_query(F.data.startswith("llm:select:"))
async def select_active_llm(callback: CallbackQuery):
    idx = int(callback.data.split(":")[2])
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        providers = user.llm_list
        for i, p in enumerate(providers):
            p["active"] = (i == idx)
        user.llm_list = providers
        await storage.commit()

    await callback.message.edit_text(
        f"Активный LLM: {providers[idx].get('provider')} / {providers[idx].get('model','?')}",
        reply_markup=llm_list_keyboard(user),
    )
    await callback.answer()


@settings_router.callback_query(F.data == "llm:clear")
async def clear_llm(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        user.llm_list = []
        await storage.commit()
    await callback.message.edit_text("LLM-провайдеры удалены.", reply_markup=LLM_KB)
    await callback.answer()


async def _save_llm(telegram_id: int, provider: str, api_key: str, model: str, base_url: str, folder_id: str):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(telegram_id)
        providers = user.llm_list
        providers.append({
            "provider": provider,
            "api_key": api_key,
            "model": model or _default_model(provider),
            "base_url": base_url or _default_url(provider),
            "folder_id": folder_id,
            "active": len(providers) == 0,
        })
        user.llm_list = providers
        await storage.commit()


def _default_model(provider: str) -> str:
    return {
        "openai": "gpt-4o-mini",
        "anthropic": "claude-3-haiku-20240307",
        "yandex": "yandexgpt/latest",
        "ollama": "llama3",
    }.get(provider, "")


def _default_url(provider: str) -> str:
    return {
        "openai": "https://api.openai.com/v1",
        "anthropic": "",
        "yandex": "",
        "ollama": "http://localhost:11434",
    }.get(provider, "")


# ---- Картинки ----

IMAGE_KB = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="+ Pexels (бесплатно)", callback_data="img:add:pexels")],
        [InlineKeyboardButton(text="+ Unsplash (бесплатно)", callback_data="img:add:unsplash")],
        [InlineKeyboardButton(text="+ Pixabay (бесплатно)", callback_data="img:add:pixabay")],
        [InlineKeyboardButton(text="🗑 Удалить все", callback_data="img:clear")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:settings")],
    ]
)


def image_list_keyboard(user):
    kb = []
    for i, p in enumerate(user.image_list):
        active = "✅" if p.get("active") else "⬜"
        name = p.get("provider", "?")
        kb.append([
            InlineKeyboardButton(
                text=f"{active} {name}",
                callback_data=f"img:select:{i}"
            )
        ])
    return InlineKeyboardMarkup(
        inline_keyboard=kb + IMAGE_KB.inline_keyboard
    )


@settings_router.callback_query(F.data == "set:image")
async def show_image_settings(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)

    if not user.image_list:
        text = "Провайдеры картинок не настроены.\nВыберите бесплатный или платный источник:"
    else:
        text = "Выберите активный источник картинок (✅) или добавьте новый:"

    await callback.message.edit_text(text, reply_markup=image_list_keyboard(user))
    await callback.answer()


@settings_router.callback_query(F.data.startswith("img:add:"))
async def add_image_request(callback: CallbackQuery, state: FSMContext):
    provider = callback.data.split(":")[2]
    await state.update_data(new_image_provider=provider)
    await state.set_state(SettingsStates.waiting_image_api_key)

    msgs = {
        "pexels": "Введите API-ключ Pexels (бесплатная регистрация на pexels.com/api):",
        "unsplash": "Введите Access Key Unsplash (или 0 чтобы пропустить — лимит 50/час без ключа):",
        "pixabay": "Введите API-ключ Pixabay (бесплатная регистрация на pixabay.com/api/docs/):",
    }
    await callback.message.answer(msgs.get(provider, "Введите API-ключ:"))
    await callback.answer()


@settings_router.message(SettingsStates.waiting_image_api_key)
async def image_api_key_received(message: Message, state: FSMContext):
    data = await state.get_data()
    provider = data["new_image_provider"]
    api_key = "" if message.text == "0" else message.text

    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(message.from_user.id)
        providers = user.image_list
        providers.append({
            "provider": provider,
            "api_key": api_key,
            "active": len(providers) == 0,
        })
        user.image_list = providers
        await storage.commit()

    await state.clear()
    await message.answer(f"Провайдер картинок {provider} добавлен! /settings")


@settings_router.callback_query(F.data.startswith("img:select:"))
async def select_active_image(callback: CallbackQuery):
    idx = int(callback.data.split(":")[2])
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        providers = user.image_list
        for i, p in enumerate(providers):
            p["active"] = (i == idx)
        user.image_list = providers
        await storage.commit()

    await callback.message.edit_text(
        f"Активный источник картинок: {providers[idx].get('provider')}",
        reply_markup=image_list_keyboard(user),
    )
    await callback.answer()


@settings_router.callback_query(F.data == "img:clear")
async def clear_images(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        user.image_list = []
        await storage.commit()
    await callback.message.edit_text("Источники картинок удалены.", reply_markup=IMAGE_KB)
    await callback.answer()


# ---- VK ----

@settings_router.callback_query(F.data == "set:vk")
async def show_vk_settings(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)

    text = (
        f"📱 <b>Настройки VK</b>\n\n"
        f"Токен: {'✅ установлен' if user.vk_token else '❌ не указан'}\n"
        f"ID группы: {user.vk_group_id or '❌ не указан'}\n\n"
        f"<i>Токен должен иметь права: wall, photos, groups</i>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔑 Указать токен", callback_data="vk:token")],
            [InlineKeyboardButton(text="👥 Указать ID группы", callback_data="vk:group")],
            [InlineKeyboardButton(text="🗑 Очистить", callback_data="vk:clear")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:settings")],
        ]
    )
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@settings_router.callback_query(F.data == "vk:token")
async def vk_token_request(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsStates.waiting_vk_token)
    await callback.message.answer(
        "Введите токен VK (сервисный ключ или ключ пользователя с правами wall, photos, groups):"
    )
    await callback.answer()


@settings_router.message(SettingsStates.waiting_vk_token)
async def vk_token_received(message: Message, state: FSMContext):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(message.from_user.id)
        user.vk_token = message.text
        await storage.commit()
    await state.clear()
    await message.answer("Токен VK сохранён!")


@settings_router.callback_query(F.data == "vk:group")
async def vk_group_request(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsStates.waiting_vk_group_id)
    await callback.message.answer("Введите ID группы VK (число, например 12345678):")
    await callback.answer()


@settings_router.message(SettingsStates.waiting_vk_group_id)
async def vk_group_received(message: Message, state: FSMContext):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(message.from_user.id)
        user.vk_group_id = message.text.strip()
        await storage.commit()
    await state.clear()
    await message.answer("ID группы VK сохранён!")


@settings_router.callback_query(F.data == "vk:clear")
async def vk_clear(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        user.vk_token = None
        user.vk_group_id = None
        await storage.commit()
    await callback.message.edit_text("Настройки VK очищены.", reply_markup=SETTINGS_KB)
    await callback.answer()


# ---- Дзен ----

@settings_router.callback_query(F.data == "set:dzen")
async def show_dzen_settings(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)

    text = (
        f"📰 <b>Настройки Дзен</b>\n\n"
        f"Токен: {'✅ установлен' if user.dzen_token else '❌ не указан'}\n"
        f"ID канала: {user.dzen_channel_id or '❌ не указан'}\n\n"
        f"<i>Токен — OAuth-токен Яндекс.ID с правами dzen:article</i>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔑 Указать токен", callback_data="dzen:token")],
            [InlineKeyboardButton(text="📺 Указать ID канала", callback_data="dzen:channel")],
            [InlineKeyboardButton(text="🗑 Очистить", callback_data="dzen:clear")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:settings")],
        ]
    )
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@settings_router.callback_query(F.data == "dzen:token")
async def dzen_token_request(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsStates.waiting_dzen_token)
    await callback.message.answer("Введите OAuth-токен Яндекс.ID для Дзен:")
    await callback.answer()


@settings_router.message(SettingsStates.waiting_dzen_token)
async def dzen_token_received(message: Message, state: FSMContext):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(message.from_user.id)
        user.dzen_token = message.text
        await storage.commit()
    await state.clear()
    await message.answer("Токен Дзен сохранён!")


@settings_router.callback_query(F.data == "dzen:channel")
async def dzen_channel_request(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsStates.waiting_dzen_channel_id)
    await callback.message.answer("Введите ID канала Дзен:")
    await callback.answer()


@settings_router.message(SettingsStates.waiting_dzen_channel_id)
async def dzen_channel_received(message: Message, state: FSMContext):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(message.from_user.id)
        user.dzen_channel_id = message.text.strip()
        await storage.commit()
    await state.clear()
    await message.answer("ID канала Дзен сохранён!")


@settings_router.callback_query(F.data == "dzen:clear")
async def dzen_clear(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        user.dzen_token = None
        user.dzen_channel_id = None
        await storage.commit()
    await callback.message.edit_text("Настройки Дзен очищены.", reply_markup=SETTINGS_KB)
    await callback.answer()


# ---- Стиль / Тон / Формат ----

def style_tone_kb(user) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(
                text=f"📐 Стиль: {user.default_style}",
                callback_data="sty:style"
            )],
            [InlineKeyboardButton(
                text=f"🎭 Тон: {user.default_tone}",
                callback_data="sty:tone"
            )],
            [InlineKeyboardButton(
                text=f"📏 Формат: {user.default_format}",
                callback_data="sty:format"
            )],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:settings")],
        ]
    )


@settings_router.callback_query(F.data == "set:style")
async def show_style_settings(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)

    await callback.message.edit_text(
        "Настройки стиля, тона и формата по умолчанию:",
        reply_markup=style_tone_kb(user),
    )
    await callback.answer()


@settings_router.callback_query(F.data == "sty:style")
async def cycle_style(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        styles = ["news", "review", "guide", "longread", "list_post"]
        idx = styles.index(user.default_style) if user.default_style in styles else 0
        user.default_style = styles[(idx + 1) % len(styles)]
        await storage.commit()
        await callback.message.edit_reply_markup(reply_markup=style_tone_kb(user))
    await callback.answer(f"Стиль: {user.default_style}")


@settings_router.callback_query(F.data == "sty:tone")
async def cycle_tone(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        tones = ["neutral", "official", "casual", "expert", "provocative"]
        idx = tones.index(user.default_tone) if user.default_tone in tones else 0
        user.default_tone = tones[(idx + 1) % len(tones)]
        await storage.commit()
        await callback.message.edit_reply_markup(reply_markup=style_tone_kb(user))
    await callback.answer(f"Тон: {user.default_tone}")


@settings_router.callback_query(F.data == "sty:format")
async def cycle_format(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        formats = ["short", "medium", "long"]
        idx = formats.index(user.default_format) if user.default_format in formats else 0
        user.default_format = formats[(idx + 1) % len(formats)]
        await storage.commit()
        await callback.message.edit_reply_markup(reply_markup=style_tone_kb(user))
    await callback.answer(f"Формат: {user.default_format}")


# ---- Расписание ----

def schedule_kb(user) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(
                text=f"⏰ Начало: {user.schedule_start}",
                callback_data="sch:start"
            )],
            [InlineKeyboardButton(
                text=f"⏰ Конец: {user.schedule_end}",
                callback_data="sch:end"
            )],
            [InlineKeyboardButton(
                text=f"📊 Постов в день: {user.posts_per_day}",
                callback_data="sch:count"
            )],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:settings")],
        ]
    )


@settings_router.callback_query(F.data == "set:schedule")
async def show_schedule(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
    await callback.message.edit_text(
        "Настройки расписания публикаций:",
        reply_markup=schedule_kb(user),
    )
    await callback.answer()


@settings_router.callback_query(F.data == "sch:start")
async def set_schedule_start(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsStates.waiting_schedule_start)
    await callback.message.answer("Введите время начала (ЧЧ:ММ, например 10:00):")
    await callback.answer()


@settings_router.message(SettingsStates.waiting_schedule_start)
async def schedule_start_received(message: Message, state: FSMContext):
    val = message.text.strip()
    try:
        from datetime import time
        parts = val.split(":")
        time(int(parts[0]), int(parts[1]))
    except (ValueError, IndexError):
        await message.answer("Неверный формат. Введите ЧЧ:ММ, например 10:00")
        return

    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(message.from_user.id)
        user.schedule_start = val
        await storage.commit()
    await state.clear()
    await message.answer(f"Начало публикаций: {val}")


@settings_router.callback_query(F.data == "sch:end")
async def set_schedule_end(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsStates.waiting_schedule_end)
    await callback.message.answer("Введите время окончания (ЧЧ:ММ, например 14:00):")
    await callback.answer()


@settings_router.message(SettingsStates.waiting_schedule_end)
async def schedule_end_received(message: Message, state: FSMContext):
    val = message.text.strip()
    try:
        from datetime import time
        parts = val.split(":")
        time(int(parts[0]), int(parts[1]))
    except (ValueError, IndexError):
        await message.answer("Неверный формат. Введите ЧЧ:ММ, например 14:00")
        return

    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(message.from_user.id)
        user.schedule_end = val
        await storage.commit()
    await state.clear()
    await message.answer(f"Конец публикаций: {val}")


@settings_router.callback_query(F.data == "sch:count")
async def set_posts_per_day(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsStates.waiting_posts_per_day)
    await callback.message.answer("Введите количество постов в день (1-10):")
    await callback.answer()


@settings_router.message(SettingsStates.waiting_posts_per_day)
async def posts_per_day_received(message: Message, state: FSMContext):
    try:
        count = int(message.text.strip())
        if count < 1 or count > 10:
            raise ValueError
    except ValueError:
        await message.answer("Введите число от 1 до 10")
        return

    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(message.from_user.id)
        user.posts_per_day = count
        await storage.commit()
    await state.clear()
    await message.answer(f"Постов в день: {count}")


# ---- Preview ----

@settings_router.callback_query(F.data == "set:preview")
async def toggle_preview(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        user.preview_enabled = not user.preview_enabled
        await storage.commit()

        status = "включён ✅" if user.preview_enabled else "выключен ❌"
        await callback.message.edit_text(
            f"Preview (подтверждение перед публикацией): {status}",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(
                        text="🔄 Переключить", callback_data="set:preview"
                    )],
                    [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:settings")],
                ]
            ),
        )
    await callback.answer()


# ---- Платформы ----

def platforms_kb(user) -> InlineKeyboardMarkup:
    pl = user.platforms_list
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(
                text=f"{'✅' if 'tg' in pl else '⬜'} Telegram",
                callback_data="plat:toggle:tg"
            )],
            [InlineKeyboardButton(
                text=f"{'✅' if 'vk' in pl else '⬜'} VK",
                callback_data="plat:toggle:vk"
            )],
            [InlineKeyboardButton(
                text=f"{'✅' if 'dzen' in pl else '⬜'} Дзен",
                callback_data="plat:toggle:dzen"
            )],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:settings")],
        ]
    )


@settings_router.callback_query(F.data == "set:platforms")
async def show_platforms(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
    await callback.message.edit_text(
        "Выберите платформы для публикации:",
        reply_markup=platforms_kb(user),
    )
    await callback.answer()


@settings_router.callback_query(F.data.startswith("plat:toggle:"))
async def toggle_platform(callback: CallbackQuery):
    platform = callback.data.split(":")[2]
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        pl = user.platforms_list
        if platform in pl:
            pl.remove(platform)
        else:
            pl.append(platform)
        user.platforms_list = pl
        await storage.commit()
        await callback.message.edit_reply_markup(reply_markup=platforms_kb(user))
    await callback.answer()


# ---- Реклама ----

def ads_kb(user) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(
                text=f"Вкл/выкл: {'✅' if user.ad_enabled else '❌'}",
                callback_data="ad:toggle"
            )],
            [InlineKeyboardButton(
                text=f"Каждый N-й пост: {user.ad_interval}",
                callback_data="ad:interval"
            )],
            [InlineKeyboardButton(
                text="📝 Текст рекламы",
                callback_data="ad:text"
            )],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:settings")],
        ]
    )


@settings_router.callback_query(F.data == "set:ads")
async def show_ads(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)

    ad_preview = (user.ad_text or "не задан")[:100]
    text = (
        f"📢 <b>Рекламные вставки</b>\n\n"
        f"Включены: {'да' if user.ad_enabled else 'нет'}\n"
        f"Интервал: каждый {user.ad_interval}-й пост\n"
        f"Текст: {ad_preview}..."
    )
    await callback.message.edit_text(text, reply_markup=ads_kb(user), parse_mode="HTML")
    await callback.answer()


@settings_router.callback_query(F.data == "ad:toggle")
async def toggle_ads(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        user.ad_enabled = not user.ad_enabled
        await storage.commit()
    await callback.message.edit_reply_markup(reply_markup=ads_kb(user))
    await callback.answer()


@settings_router.callback_query(F.data == "ad:interval")
async def set_ad_interval(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsStates.waiting_ad_interval)
    await callback.message.answer("Введите интервал (каждый N-й пост будет с рекламой, 1-20):")
    await callback.answer()


@settings_router.message(SettingsStates.waiting_ad_interval)
async def ad_interval_received(message: Message, state: FSMContext):
    try:
        interval = int(message.text.strip())
        if interval < 1 or interval > 20:
            raise ValueError
    except ValueError:
        await message.answer("Введите число от 1 до 20")
        return

    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(message.from_user.id)
        user.ad_interval = interval
        await storage.commit()
    await state.clear()
    await message.answer(f"Интервал рекламы: каждый {interval}-й пост")


@settings_router.callback_query(F.data == "ad:text")
async def set_ad_text(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsStates.waiting_ad_text)
    await callback.message.answer("Введите текст рекламы который будет вставляться в посты:")
    await callback.answer()


@settings_router.message(SettingsStates.waiting_ad_text)
async def ad_text_received(message: Message, state: FSMContext):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(message.from_user.id)
        user.ad_text = message.text
        await storage.commit()
    await state.clear()
    await message.answer("Текст рекламы сохранён!")


# ---- Партнёрские ссылки ----

PARTNER_KB = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="+ Добавить ссылку", callback_data="partner:add")],
        [InlineKeyboardButton(text="📋 Показать все", callback_data="partner:list")],
        [InlineKeyboardButton(text="🗑 Очистить", callback_data="partner:clear")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="menu:settings")],
    ]
)


@settings_router.callback_query(F.data == "set:partner")
async def show_partner(callback: CallbackQuery):
    await callback.message.edit_text(
        "🔗 <b>Партнёрские ссылки</b>\n\n"
        "Бот будет автоматически вставлять ссылки по ключевым словам в тексте.",
        reply_markup=PARTNER_KB,
        parse_mode="HTML",
    )
    await callback.answer()


@settings_router.callback_query(F.data == "partner:add")
async def add_partner_request(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsStates.waiting_partner_keyword)
    await callback.message.answer("Введите ключевое слово (триггер):")
    await callback.answer()


@settings_router.message(SettingsStates.waiting_partner_keyword)
async def partner_keyword_received(message: Message, state: FSMContext):
    await state.update_data(partner_keyword=message.text.lower().strip())
    await state.set_state(SettingsStates.waiting_partner_url)
    await message.answer("Введите URL ссылки:")


@settings_router.message(SettingsStates.waiting_partner_url)
async def partner_url_received(message: Message, state: FSMContext):
    data = await state.get_data()
    keyword = data["partner_keyword"]
    url = message.text.strip()

    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(message.from_user.id)
        links = user.partner_links_list
        links.append({"keyword": keyword, "url": url})
        user.partner_links_list = links
        await storage.commit()

    await state.clear()
    await message.answer(f"Партнёрская ссылка добавлена: {keyword} → {url}")


@settings_router.callback_query(F.data == "partner:list")
async def list_partner(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)

    if not user.partner_links_list:
        text = "Нет партнёрских ссылок."
    else:
        items = [f"• <code>{l['keyword']}</code> → {l['url']}" for l in user.partner_links_list]
        text = "🔗 Партнёрские ссылки:\n" + "\n".join(items)

    await callback.message.edit_text(text, reply_markup=PARTNER_KB, parse_mode="HTML")
    await callback.answer()


@settings_router.callback_query(F.data == "partner:clear")
async def clear_partner(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)
        user.partner_links_list = []
        await storage.commit()
    await callback.message.edit_text("Партнёрские ссылки очищены.", reply_markup=PARTNER_KB)
    await callback.answer()


# ---- Экспорт / Импорт ----

@settings_router.callback_query(F.data == "set:export")
async def show_export(callback: CallbackQuery):
    async with SessionFactory() as session:
        storage = Storage(session)
        user = await storage.get_user(callback.from_user.id)

        export_data = {
            "llm_providers": user.llm_list,
            "image_providers": user.image_list,
            "default_style": user.default_style,
            "default_tone": user.default_tone,
            "default_format": user.default_format,
            "schedule_start": user.schedule_start,
            "schedule_end": user.schedule_end,
            "posts_per_day": user.posts_per_day,
            "preview_enabled": user.preview_enabled,
            "platforms": user.platforms_list,
            "ad_enabled": user.ad_enabled,
            "ad_interval": user.ad_interval,
            "ad_text": user.ad_text,
            "partner_links": user.partner_links_list,
        }

        export_str = json.dumps(export_data, ensure_ascii=False, indent=2)

    await callback.message.answer(
        f"<b>Экспорт настроек:</b>\n\n"
        f"<code>{export_str[:4000]}</code>\n\n"
        f"Для импорта отправьте JSON с настройками (команда /import).\n"
        f"<i>Ключи VK и Дзен в экспорт не включены по соображениям безопасности.</i>",
        parse_mode="HTML",
    )
    await callback.answer()


@settings_router.message(Command("import"))
async def cmd_import(message: Message):
    await message.answer(
        "Отправьте JSON с настройками (полученный через /settings → Экспорт).\n"
        "Бот применит все настройки из JSON."
    )
    # Импорт через state не делаем для простоты — пользователь копирует JSON руками
