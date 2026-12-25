from __future__ import annotations

import json
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import Any, Mapping

from .base import ProviderError


class JsonTransport(ABC):
    """Small injectable HTTP boundary used by every provider adapter."""

    @abstractmethod
    async def request_json(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str],
        json_body: Mapping[str, Any],
        timeout: float,
    ) -> tuple[dict[str, Any], Mapping[str, str]]:
        raise NotImplementedError

    @abstractmethod
    def stream_sse(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str],
        json_body: Mapping[str, Any],
        timeout: float,
    ) -> AsyncIterator[dict[str, Any]]:
        raise NotImplementedError


class HttpxJsonTransport(JsonTransport):
    """httpx implementation, imported lazily to keep pure unit tests lightweight."""

    async def request_json(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str],
        json_body: Mapping[str, Any],
        timeout: float,
    ) -> tuple[dict[str, Any], Mapping[str, str]]:
        try:
            import httpx
        except ImportError as exc:  # pragma: no cover - deployment guard
            raise RuntimeError("httpx is required for live model calls") from exc

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.request(
                    method, url, headers=dict(headers), json=dict(json_body)
                )
                response.raise_for_status()
                return response.json(), response.headers
        except httpx.HTTPStatusError as exc:
            body = exc.response.text[:1000]
            request_id = exc.response.headers.get("x-request-id")
            raise ProviderError(
                f"上游模型服务返回 {exc.response.status_code}: {body}",
                provider="unknown",
                capability="http",
                status_code=exc.response.status_code,
                request_id=request_id,
                retryable=exc.response.status_code in {408, 409, 429}
                or exc.response.status_code >= 500,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                f"无法连接上游模型服务: {exc}",
                provider="unknown",
                capability="http",
                retryable=True,
            ) from exc

    async def stream_sse(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str],
        json_body: Mapping[str, Any],
        timeout: float,
    ) -> AsyncIterator[dict[str, Any]]:
        try:
            import httpx
        except ImportError as exc:  # pragma: no cover - deployment guard
            raise RuntimeError("httpx is required for live model calls") from exc

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream(
                    method, url, headers=dict(headers), json=dict(json_body)
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line or line.startswith(":"):
                            continue
                        payload = line[5:].strip() if line.startswith("data:") else line
                        if payload == "[DONE]":
                            return
                        try:
                            value = json.loads(payload)
                        except json.JSONDecodeError:
                            continue
                        if isinstance(value, dict):
                            yield value
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                f"流式模型服务返回 {exc.response.status_code}",
                provider="unknown",
                capability="http",
                status_code=exc.response.status_code,
                request_id=exc.response.headers.get("x-request-id"),
                retryable=exc.response.status_code == 429
                or exc.response.status_code >= 500,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                f"流式模型连接中断: {exc}",
                provider="unknown",
                capability="http",
                retryable=True,
            ) from exc
