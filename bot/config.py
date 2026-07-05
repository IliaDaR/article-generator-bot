import os
from dataclasses import dataclass, field
from typing import Optional

from dotenv import load_dotenv

load_dotenv()


@dataclass
class Config:
    BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
    ADMIN_IDS: list[int] = field(default_factory=lambda: [])
    DB_PATH: str = os.getenv("DB_PATH", "bot.db")

    DEFAULT_STYLE: str = "news"
    DEFAULT_TONE: str = "neutral"
    DEFAULT_FORMAT: str = "medium"
    DEFAULT_SCHEDULE_START: str = "10:00"
    DEFAULT_SCHEDULE_END: str = "14:00"
    DEFAULT_POSTS_PER_DAY: int = 3
    DEFAULT_PREVIEW_ENABLED: bool = True
    DEFAULT_PLATFORMS: list[str] = field(default_factory=lambda: ["tg"])

    def __post_init__(self):
        admin_ids_str = os.getenv("ADMIN_IDS", "")
        if admin_ids_str:
            self.ADMIN_IDS = [int(x.strip()) for x in admin_ids_str.split(",")]


config = Config()
