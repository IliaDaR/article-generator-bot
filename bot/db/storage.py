from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Optional

from sqlalchemy import select, func, update, delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import config
from db.models import Base, User, Topic, Post, GenerationLog, PostEmbedding

engine = create_async_engine(f"sqlite+aiosqlite:///{config.DB_PATH}", echo=False)
SessionFactory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_session() -> AsyncSession:
    async with SessionFactory() as session:
        yield session


class Storage:
    def __init__(self, session: AsyncSession):
        self.s = session

    # ---- User ----

    async def get_user(self, telegram_id: int) -> User | None:
        return await self.s.scalar(select(User).where(User.telegram_id == telegram_id))

    async def create_user(self, telegram_id: int, name: str = "") -> User:
        user = User(telegram_id=telegram_id, name=name)
        self.s.add(user)
        await self.s.flush()
        return user

    async def get_or_create_user(self, telegram_id: int, name: str = "") -> User:
        user = await self.get_user(telegram_id)
        if not user:
            user = await self.create_user(telegram_id, name)
        return user

    async def save_user_field(self, telegram_id: int, **kwargs):
        await self.s.execute(
            update(User).where(User.telegram_id == telegram_id).values(**kwargs)
        )

    async def update_user(self, user: User, **kwargs):
        for k, v in kwargs.items():
            setattr(user, k, v)
        await self.s.flush()

    # ---- Topics ----

    async def get_topics(self, user_id: int) -> list[Topic]:
        result = await self.s.execute(
            select(Topic).where(Topic.user_id == user_id).order_by(Topic.created_at)
        )
        return list(result.scalars().all())

    async def get_topic(self, topic_id: int) -> Topic | None:
        return await self.s.scalar(select(Topic).where(Topic.id == topic_id))

    async def add_topic(self, user_id: int, name: str) -> Topic:
        topic = Topic(user_id=user_id, name=name)
        self.s.add(topic)
        await self.s.flush()
        return topic

    async def delete_topic(self, topic_id: int):
        await self.s.execute(delete(Topic).where(Topic.id == topic_id))

    # ---- Posts ----

    async def get_post(self, post_id: int) -> Post | None:
        return await self.s.scalar(select(Post).where(Post.id == post_id))

    async def get_posts(
        self,
        user_id: int,
        status: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Post]:
        q = select(Post).where(Post.user_id == user_id)
        if status:
            q = q.where(Post.status == status)
        q = q.order_by(Post.created_at.desc()).offset(offset).limit(limit)
        result = await self.s.execute(q)
        return list(result.scalars().all())

    async def get_scheduled_posts(self, user_id: int) -> list[Post]:
        result = await self.s.execute(
            select(Post).where(
                Post.user_id == user_id, Post.status == "scheduled"
            )
        )
        return list(result.scalars().all())

    async def get_pending_preview(self, user_id: int) -> list[Post]:
        result = await self.s.execute(
            select(Post).where(
                Post.user_id == user_id, Post.status == "pending_preview"
            )
        )
        return list(result.scalars().all())

    async def create_post(self, **kwargs) -> Post:
        post = Post(**kwargs)
        self.s.add(post)
        await self.s.flush()
        return post

    async def update_post(self, post_id: int, **kwargs):
        await self.s.execute(update(Post).where(Post.id == post_id).values(**kwargs))

    async def delete_post(self, post_id: int):
        await self.s.execute(delete(Post).where(Post.id == post_id))

    async def count_posts_today(self, user_id: int) -> int:
        today = datetime.utcnow().date()
        result = await self.s.scalar(
            select(func.count(Post.id)).where(
                Post.user_id == user_id,
                Post.status == "posted",
                func.date(Post.posted_at) == str(today),
            )
        )
        return result or 0

    async def count_posts_recent(self, user_id: int, days: int = 7) -> int:
        result = await self.s.scalar(
            select(func.count(Post.id)).where(
                Post.user_id == user_id, Post.status == "posted"
            )
        )
        return result or 0

    # ---- Generation Logs ----

    async def add_log(self, **kwargs) -> GenerationLog:
        log = GenerationLog(**kwargs)
        self.s.add(log)
        await self.s.flush()
        return log

    async def get_logs(self, user_id: int, limit: int = 50) -> list[GenerationLog]:
        result = await self.s.execute(
            select(GenerationLog)
            .where(GenerationLog.user_id == user_id)
            .order_by(GenerationLog.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    # ---- Embeddings ----

    async def save_embedding(self, user_id: int, post_id: int, text: str, embedding: bytes):
        text_hash = hashlib.sha256(text.encode()).hexdigest()
        emb = PostEmbedding(
            user_id=user_id,
            post_id=post_id,
            text_hash=text_hash,
            embedding=embedding,
        )
        self.s.add(emb)
        await self.s.flush()

    async def get_embeddings(self, user_id: int) -> list[PostEmbedding]:
        result = await self.s.execute(
            select(PostEmbedding).where(
                PostEmbedding.user_id == user_id,
                PostEmbedding.embedding.isnot(None),
            ).order_by(PostEmbedding.created_at.desc()).limit(100)
        )
        return list(result.scalars().all())

    async def commit(self):
        await self.s.commit()

    async def rollback(self):
        await self.s.rollback()
