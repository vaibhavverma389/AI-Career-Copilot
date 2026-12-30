import os
import re
from abc import ABC, abstractmethod
from pathlib import Path

import httpx

from app.core.config import Settings
from app.core.errors import AppError


def _sanitize_key(object_key: str) -> str:
    cleaned = object_key.replace("\\", "/").lstrip("/")
    if ".." in cleaned.split("/") or not re.match(r"^[A-Za-z0-9._/\-]+$", cleaned):
        raise AppError("invalid_storage_key", "Invalid storage object key.", 400)
    return cleaned


class PrivateStorageAdapter(ABC):
    @abstractmethod
    async def put_object(self, key: str, data: bytes, content_type: str = "application/pdf") -> str: ...

    @abstractmethod
    async def get_object(self, key: str) -> bytes: ...

    @abstractmethod
    async def delete_object(self, key: str) -> None: ...


class LocalPrivateStorage(PrivateStorageAdapter):
    """Sandboxed local filesystem private object store for dev and automated tests."""

    def __init__(self, root_dir: str) -> None:
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        safe_key = _sanitize_key(key)
        target = (self.root / safe_key).resolve()
        if self.root not in target.parents and target != self.root:
            raise AppError("invalid_storage_key", "Attempted path traversal blocked.", 400)
        return target

    async def put_object(self, key: str, data: bytes, content_type: str = "application/pdf") -> str:
        _ = content_type
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return _sanitize_key(key)

    async def get_object(self, key: str) -> bytes:
        target = self._resolve(key)
        if not target.exists():
            raise AppError("file_not_found", "Stored file could not be found.", 404)
        return target.read_bytes()

    async def delete_object(self, key: str) -> None:
        target = self._resolve(key)
        if target.exists():
            os.remove(target)


class SupabasePrivateStorage(PrivateStorageAdapter):
    """Private Supabase Storage bucket client using service-role key on the server."""

    def __init__(self, settings: Settings) -> None:
        self.base_url = settings.supabase_url.rstrip("/")
        self.bucket = settings.supabase_storage_bucket
        self.headers = {
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
            "apikey": settings.supabase_service_role_key,
        }

    async def put_object(self, key: str, data: bytes, content_type: str = "application/pdf") -> str:
        safe_key = _sanitize_key(key)
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{safe_key}"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                url,
                content=data,
                headers={**self.headers, "Content-Type": content_type, "x-upsert": "true"},
            )
        if resp.status_code >= 300:
            raise AppError("storage_error", "Failed to store file in private bucket.", 502)
        return safe_key

    async def get_object(self, key: str) -> bytes:
        safe_key = _sanitize_key(key)
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{safe_key}"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, headers=self.headers)
        if resp.status_code == 404:
            raise AppError("file_not_found", "Stored file could not be found.", 404)
        if resp.status_code >= 300:
            raise AppError("storage_error", "Failed to retrieve file from private bucket.", 502)
        return resp.content

    async def delete_object(self, key: str) -> None:
        safe_key = _sanitize_key(key)
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{safe_key}"
        async with httpx.AsyncClient(timeout=15.0) as client:
            await client.delete(url, headers=self.headers)


def get_storage_adapter(settings: Settings) -> PrivateStorageAdapter:
    if settings.storage_backend == "supabase" and settings.supabase_url and settings.supabase_service_role_key:
        return SupabasePrivateStorage(settings)
    return LocalPrivateStorage(settings.local_storage_path)
