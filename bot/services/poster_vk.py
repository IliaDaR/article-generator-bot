from __future__ import annotations

import logging
import tempfile

import httpx

from db.models import User, Post

logger = logging.getLogger(__name__)


async def post_to_vk(
    user: User,
    post: Post,
) -> tuple[bool, str | None]:
    if not user.vk_token:
        return False, "Не указан токен VK. Настройте в /settings → VK"

    if not user.vk_group_id:
        return False, "Не указан ID группы VK. Настройте в /settings → VK"

    text = build_vk_text(post)
    access_token = user.vk_token
    group_id = str(user.vk_group_id).lstrip("-")
    owner_id = f"-{group_id}"

    attachments = []

    if post.images_list:
        for img_url in post.images_list[:10]:
            photo_str = await _upload_photo_vk(access_token, group_id, img_url)
            if photo_str:
                attachments.append(photo_str)

    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            "https://api.vk.com/method/wall.post",
            params={
                "access_token": access_token,
                "owner_id": owner_id,
                "message": text,
                "attachments": ",".join(attachments) if attachments else "",
                "v": "5.199",
            },
        )
        data = resp.json()

        if data.get("error"):
            return False, data["error"].get("error_msg", "Неизвестная ошибка VK")

        post_id = data.get("response", {}).get("post_id", 0)
        platform_ids = post.platform_ids
        platform_ids["vk"] = post_id
        post.platform_ids = platform_ids

    return True, None


async def _upload_photo_vk(
    access_token: str, group_id: str, image_url: str
) -> str | None:
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            server_resp = await client.get(
                "https://api.vk.com/method/photos.getWallUploadServer",
                params={
                    "access_token": access_token,
                    "group_id": group_id,
                    "v": "5.199",
                },
            )
            server_data = server_resp.json()
            upload_url = server_data.get("response", {}).get("upload_url", "")
            if not upload_url:
                return None

            img_resp = await client.get(image_url)
            if img_resp.status_code != 200:
                return None

            import tempfile
            import os

            with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
                f.write(img_resp.content)
                tmp_path = f.name

            try:
                with open(tmp_path, "rb") as f:
                    upload_resp = await client.post(
                        upload_url,
                        files={"photo": ("photo.jpg", f, "image/jpeg")},
                    )
                upload_data = upload_resp.json()
            finally:
                os.unlink(tmp_path)

            photo_str = upload_data.get("photo")
            server = upload_data.get("server")
            hash_val = upload_data.get("hash")
            if not all([photo_str, server, hash_val]):
                return None

            save_resp = await client.get(
                "https://api.vk.com/method/photos.saveWallPhoto",
                params={
                    "access_token": access_token,
                    "group_id": group_id,
                    "photo": photo_str,
                    "server": server,
                    "hash": hash_val,
                    "v": "5.199",
                },
            )
            save_data = save_resp.json()
            saved = (save_data.get("response") or [{}])[0]
            owner_id = saved.get("owner_id")
            photo_id = saved.get("id")
            if owner_id and photo_id:
                return f"photo{owner_id}_{photo_id}"

        return None
    except Exception as e:
        logger.warning(f"VK photo upload failed: {e}")
        return None


def build_vk_text(post: Post) -> str:
    parts = []

    if post.title:
        parts.append(post.title)
    if post.subtitle:
        parts.append(post.subtitle)

    if parts:
        parts.append("")

    parts.append(post.body)

    if post.hashtags_list:
        tags = " ".join(f"#{t.strip('#')}" for t in post.hashtags_list)
        parts.append("")
        parts.append(tags)

    return "\n".join(parts)
