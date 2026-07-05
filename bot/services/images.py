from __future__ import annotations

import logging
from abc import ABC, abstractmethod

import httpx

from db.models import User

logger = logging.getLogger(__name__)


class ImageError(Exception):
    pass


class BaseImageProvider(ABC):
    @abstractmethod
    async def search(self, query: str, count: int, api_key: str) -> list[str]:
        ...


class PexelsProvider(BaseImageProvider):
    async def search(self, query: str, count: int, api_key: str) -> list[str]:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                "https://api.pexels.com/v1/search",
                params={"query": query, "per_page": min(count, 10)},
                headers={"Authorization": api_key},
            )
            data = resp.json()
            if resp.status_code != 200:
                raise ImageError(data.get("error", f"HTTP {resp.status_code}"))
            return [photo["src"]["large"] for photo in data.get("photos", [])]


class UnsplashProvider(BaseImageProvider):
    async def search(self, query: str, count: int, api_key: str) -> list[str]:
        async with httpx.AsyncClient(timeout=30) as client:
            headers = {"Accept-Version": "v1"}
            if api_key:
                headers["Authorization"] = f"Client-ID {api_key}"

            resp = await client.get(
                "https://api.unsplash.com/photos/random",
                params={"query": query, "count": min(count, 5), "orientation": "landscape"},
                headers=headers,
            )
            data = resp.json()
            if resp.status_code != 200:
                raise ImageError(f"Unsplash HTTP {resp.status_code}: {str(data)[:200]}")

            if isinstance(data, dict):
                return [data.get("urls", {}).get("regular", "")]
            return [p.get("urls", {}).get("regular", "") for p in data]


class PixabayProvider(BaseImageProvider):
    async def search(self, query: str, count: int, api_key: str) -> list[str]:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                "https://pixabay.com/api/",
                params={
                    "key": api_key,
                    "q": query,
                    "per_page": min(count, 10),
                    "image_type": "photo",
                    "safesearch": "true",
                },
            )
            data = resp.json()
            if resp.status_code != 200:
                raise ImageError(f"Pixabay HTTP {resp.status_code}")
            return [h["largeImageURL"] for h in data.get("hits", [])]


IMAGE_PROVIDERS = {
    "pexels": PexelsProvider(),
    "unsplash": UnsplashProvider(),
    "pixabay": PixabayProvider(),
}


async def search_images(
    user: User,
    query: str,
    count: int = 1,
) -> list[str]:
    config = user.get_active_image()
    if not config:
        return []

    provider_name = config.get("provider", "pexels")
    provider = IMAGE_PROVIDERS.get(provider_name)
    if not provider:
        return []

    try:
        images = await provider.search(
            query, count, config.get("api_key", "")
        )
        return [url for url in images if url]
    except Exception as e:
        logger.warning(f"Image search failed for '{query}': {e}")
        return []
