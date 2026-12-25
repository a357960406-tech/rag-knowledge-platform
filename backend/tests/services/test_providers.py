from __future__ import annotations

import unittest
from collections.abc import AsyncIterator
from typing import Any, Mapping

from app.providers import ChatMessage, ModelClientFactory, ModelSpec, RerankCandidate
from app.providers.mock import DeterministicEmbeddingModel
from app.providers.openai_compatible import (
    OpenAICompatibleChatModel,
    OpenAICompatibleEmbeddingModel,
    OpenAICompatibleRerankModel,
    OpenAIEndpoint,
)
from app.providers.tongyi import TongyiQwenOcrModel
from app.providers.transport import JsonTransport


class FakeTransport(JsonTransport):
    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self.responses = responses
        self.calls: list[dict[str, Any]] = []
        self.stream_values: list[dict[str, Any]] = []

    async def request_json(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str],
        json_body: Mapping[str, Any],
        timeout: float,
    ) -> tuple[dict[str, Any], Mapping[str, str]]:
        self.calls.append(
            {
                "method": method,
                "url": url,
                "headers": dict(headers),
                "json": dict(json_body),
                "timeout": timeout,
            }
        )
        return self.responses.pop(0), {"x-request-id": "header-request"}

    async def stream_sse(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str],
        json_body: Mapping[str, Any],
        timeout: float,
    ) -> AsyncIterator[dict[str, Any]]:
        self.calls.append({"url": url, "json": dict(json_body)})
        for value in self.stream_values:
            yield value


class ProviderAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_openai_chat_normalizes_response_and_request(self) -> None:
        transport = FakeTransport(
            [
                {
                    "id": "req-1",
                    "model": "resolved/model",
                    "choices": [
                        {
                            "message": {"content": "答案"},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 10,
                        "completion_tokens": 3,
                        "total_tokens": 13,
                    },
                }
            ]
        )
        endpoint = OpenAIEndpoint(
            "openrouter",
            "https://openrouter.ai/api/v1",
            "secret",
            "requested/model",
            "chat/completions",
            headers={"X-Title": "Knowledge Hub"},
            default_body={"model": "must-not-override", "top_p": 0.8},
        )
        model = OpenAICompatibleChatModel(endpoint, transport=transport)
        result = await model.complete([ChatMessage("user", "你好")])

        self.assertEqual(result.content, "答案")
        self.assertEqual(result.resolved_model, "resolved/model")
        self.assertEqual(result.usage.total_tokens, 13)
        self.assertEqual(transport.calls[0]["url"], "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(transport.calls[0]["headers"]["Authorization"], "Bearer secret")
        self.assertEqual(transport.calls[0]["json"]["model"], "requested/model")
        self.assertEqual(transport.calls[0]["json"]["top_p"], 0.8)

    async def test_stream_normalizes_sse_chunks(self) -> None:
        transport = FakeTransport([])
        transport.stream_values = [
            {"id": "a", "choices": [{"delta": {"content": "你"}}]},
            {
                "id": "a",
                "choices": [{"delta": {"content": "好"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 2},
            },
        ]
        model = OpenAICompatibleChatModel(
            OpenAIEndpoint("aihubmix", "https://aihubmix.com/v1", "k", "m", "chat/completions"),
            transport=transport,
        )
        events = [event async for event in model.stream([ChatMessage("user", "hi")])]
        self.assertEqual("".join(event.delta for event in events), "你好")
        self.assertEqual(events[-1].usage.total_tokens, 3)
        self.assertTrue(transport.calls[0]["json"]["stream"])

    async def test_embedding_and_rerank_are_normalized(self) -> None:
        transport = FakeTransport(
            [
                {
                    "data": [
                        {"index": 1, "embedding": [0, 1]},
                        {"index": 0, "embedding": [1, 0]},
                    ],
                    "usage": {"total_tokens": 4},
                },
                {
                    "results": [
                        {"index": 1, "relevance_score": 0.9},
                        {"index": 0, "relevance_score": 0.4},
                    ]
                },
            ]
        )
        endpoint = OpenAIEndpoint("aihubmix", "https://aihubmix.com/v1", "k", "m", "embeddings")
        embedding = OpenAICompatibleEmbeddingModel(endpoint, transport=transport)
        embedded = await embedding.embed(["a", "b"], input_type="document")
        self.assertEqual(embedded.vectors, ((1.0, 0.0), (0.0, 1.0)))
        self.assertEqual(embedded.dimension, 2)

        rerank = OpenAICompatibleRerankModel(
            OpenAIEndpoint("aihubmix", "https://aihubmix.com/v1", "k", "r", "rerank"),
            transport=transport,
        )
        ranked = await rerank.rerank(
            "q",
            [RerankCandidate("c1", "one"), RerankCandidate("c2", "two")],
        )
        self.assertEqual([item.chunk_id for item in ranked.items], ["c2", "c1"])

    async def test_tongyi_ocr_returns_structured_markdown_blocks(self) -> None:
        transport = FakeTransport(
            [
                {
                    "id": "ocr-1",
                    "choices": [
                        {
                            "message": {
                                "content": "# 标题\n\n正文\n\n| A | B |\n| --- | --- |\n| 1 | 2 |"
                            }
                        }
                    ],
                }
            ]
        )
        model = TongyiQwenOcrModel(api_key="k", transport=transport)
        result = await model.recognize(b"fake-image", mime_type="image/png")
        self.assertEqual([block.kind for block in result.blocks], ["heading", "paragraph", "table"])
        image_url = transport.calls[0]["json"]["messages"][0]["content"][0]["image_url"]["url"]
        self.assertTrue(image_url.startswith("data:image/png;base64,"))

    async def test_factory_uses_deterministic_mock_without_key(self) -> None:
        factory = ModelClientFactory()
        model = factory.create_embedding(
            ModelSpec("tongyi", "embedding", "dev-embedding", options={"dimension": 16})
        )
        self.assertIsInstance(model, DeterministicEmbeddingModel)
        first = await model.embed(["稳定"], input_type="query")
        second = await model.embed(["稳定"], input_type="query")
        self.assertEqual(first.vectors, second.vectors)


if __name__ == "__main__":
    unittest.main()
