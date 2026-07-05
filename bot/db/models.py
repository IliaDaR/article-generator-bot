from __future__ import annotations

import json
from datetime import datetime, time
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    Time,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), default="")

    llm_providers: Mapped[str] = mapped_column(Text, default="[]")
    image_providers: Mapped[str] = mapped_column(Text, default="[]")

    telegram_channel_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    vk_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    vk_group_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    dzen_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    dzen_channel_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    default_style: Mapped[str] = mapped_column(String(50), default="news")
    default_tone: Mapped[str] = mapped_column(String(50), default="neutral")
    default_format: Mapped[str] = mapped_column(String(50), default="medium")

    schedule_start: Mapped[str] = mapped_column(String(5), default="10:00")
    schedule_end: Mapped[str] = mapped_column(String(5), default="14:00")
    posts_per_day: Mapped[int] = mapped_column(Integer, default=3)

    preview_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    platforms: Mapped[str] = mapped_column(Text, default='["tg"]')

    ad_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    ad_interval: Mapped[int] = mapped_column(Integer, default=5)
    ad_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    partner_links: Mapped[str] = mapped_column(Text, default="[]")

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    topics: Mapped[list[Topic]] = relationship("Topic", back_populates="user", cascade="all, delete-orphan")
    posts: Mapped[list[Post]] = relationship("Post", back_populates="user", cascade="all, delete-orphan")

    @property
    def llm_list(self) -> list[dict]:
        return json.loads(self.llm_providers)

    @llm_list.setter
    def llm_list(self, value: list[dict]):
        self.llm_providers = json.dumps(value, ensure_ascii=False)

    @property
    def image_list(self) -> list[dict]:
        return json.loads(self.image_providers)

    @image_list.setter
    def image_list(self, value: list[dict]):
        self.image_providers = json.dumps(value, ensure_ascii=False)

    @property
    def platforms_list(self) -> list[str]:
        return json.loads(self.platforms)

    @platforms_list.setter
    def platforms_list(self, value: list[str]):
        self.platforms = json.dumps(value, ensure_ascii=False)

    @property
    def partner_links_list(self) -> list[dict]:
        return json.loads(self.partner_links)

    @partner_links_list.setter
    def partner_links_list(self, value: list[dict]):
        self.partner_links = json.dumps(value, ensure_ascii=False)

    def get_active_llm(self) -> dict | None:
        for p in self.llm_list:
            if p.get("active"):
                return p
        return self.llm_list[0] if self.llm_list else None

    def get_active_image(self) -> dict | None:
        for p in self.image_list:
            if p.get("active"):
                return p
        return self.image_list[0] if self.image_list else None


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped[User] = relationship("User", back_populates="topics")


class Post(Base):
    __tablename__ = "posts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    topic_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)

    title: Mapped[str] = mapped_column(Text, default="")
    subtitle: Mapped[str] = mapped_column(Text, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[str] = mapped_column(Text, default="[]")

    style: Mapped[str] = mapped_column(String(50), default="news")
    tone: Mapped[str] = mapped_column(String(50), default="neutral")
    format: Mapped[str] = mapped_column(String(50), default="medium")

    images: Mapped[str] = mapped_column(Text, default="[]")
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)

    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    platform_post_ids: Mapped[str] = mapped_column(Text, default="{}")

    stats_views: Mapped[int] = mapped_column(Integer, default=0)
    stats_likes: Mapped[int] = mapped_column(Integer, default=0)
    stats_reposts: Mapped[int] = mapped_column(Integer, default=0)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    user: Mapped[User] = relationship("User", back_populates="posts")
    topic: Mapped[Topic | None] = relationship("Topic")

    @property
    def hashtags_list(self) -> list[str]:
        return json.loads(self.hashtags)

    @hashtags_list.setter
    def hashtags_list(self, value: list[str]):
        self.hashtags = json.dumps(value, ensure_ascii=False)

    @property
    def images_list(self) -> list[str]:
        return json.loads(self.images)

    @images_list.setter
    def images_list(self, value: list[str]):
        self.images = json.dumps(value, ensure_ascii=False)

    @property
    def platform_ids(self) -> dict:
        return json.loads(self.platform_post_ids)

    @platform_ids.setter
    def platform_ids(self, value: dict):
        self.platform_post_ids = json.dumps(value, ensure_ascii=False)


class GenerationLog(Base):
    __tablename__ = "gen_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    post_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("posts.id", ondelete="SET NULL"), nullable=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"))

    provider: Mapped[str] = mapped_column(String(100))
    model: Mapped[str] = mapped_column(String(100))
    prompt_sent: Mapped[str] = mapped_column(Text)
    response_raw: Mapped[str] = mapped_column(Text, default="")
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class PostEmbedding(Base):
    __tablename__ = "post_embeddings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    post_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("posts.id", ondelete="SET NULL"), nullable=True)
    text_hash: Mapped[str] = mapped_column(String(64), index=True)
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    post: Mapped[Post | None] = relationship("Post")
