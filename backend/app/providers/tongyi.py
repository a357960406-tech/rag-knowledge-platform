from __future__ import annotations

import base64
import re
from typing import Any, Mapping

from .base import OcrBlock, OcrModel, OcrResult, ProviderError
from .openai_compatible import OpenAIEndpoint, _request_id
from .transport import HttpxJsonTransport, JsonTransport


DEFAULT_TONGYI_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
DEFAULT_TONGYI_RERANK_URL = (
    "https://dashscope.aliyuncs.com/compatible-api/v1/reranks"
)


def markdown_to_ocr_blocks(markdown: str) -> tuple[OcrBlock, ...]:
    """Turn Qwen-OCR Markdown into portable blocks without trusting HTML."""

    blocks: list[OcrBlock] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            text = "\n".join(buffer).strip()
            if text:
                blocks.append(OcrBlock("paragraph", text))
            buffer.clear()

    lines = markdown.replace("\r\n", "\n").split("\n")
    index = 0
    while index < len(lines):
        stripped = lines[index].strip()
        if not stripped:
            flush()
            index += 1
            continue
        if stripped.startswith("#"):
            flush()
            blocks.append(OcrBlock("heading", stripped.lstrip("#").strip()))
            index += 1
            continue
        if "|" in stripped and index + 1 < len(lines):
            separator = lines[index + 1].strip()
            if re.match(r"^\|?\s*:?-{3,}", separator):
                flush()
                table_lines = [stripped, separator]
                index += 2
                while index < len(lines) and "|" in lines[index]:
                    table_lines.append(lines[index].strip())
                    index += 1
                blocks.append(OcrBlock("table", "\n".join(table_lines)))
                continue
        if re.match(r"^(?:[-*+] |\d+[.)] )", stripped):
            flush()
            list_lines = [stripped]
            index += 1
            while index < len(lines) and re.match(
                r"^(?:\s*[-*+] |\s*\d+[.)] )", lines[index]
            ):
                list_lines.append(lines[index].strip())
                index += 1
            blocks.append(OcrBlock("list", "\n".join(list_lines)))
            continue
        buffer.append(stripped)
        index += 1
    flush()
    return tuple(blocks) or (OcrBlock("unknown", markdown.strip()),)


class TongyiQwenOcrModel(OcrModel):
    """Qwen OCR through DashScope's OpenAI-compatible multimodal endpoint.

    Only the image bytes supplied by the document pipeline are sent.  The
    original file and unrelated pages never leave the server.
    """

    provider = "tongyi"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "qwen-vl-ocr-latest",
        base_url: str = DEFAULT_TONGYI_BASE_URL,
        timeout: float = 120.0,
        transport: JsonTransport | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        self.model = model
        self.endpoint = OpenAIEndpoint(
            provider=self.provider,
            base_url=base_url,
            api_key=api_key,
            model=model,
            path="chat/completions",
            timeout=timeout,
            headers=headers or {},
        )
        self.transport = transport or HttpxJsonTransport()

    async def recognize(
        self,
        image: bytes,
        *,
        mime_type: str,
        prompt: str | None = None,
    ) -> OcrResult:
        if not image:
            raise ValueError("OCR image cannot be empty")
        encoded = base64.b64encode(image).decode("ascii")
        instruction = prompt or (
            "识别图片中的全部文字与表格，保留阅读顺序和标题层级。"
            "用 Markdown 输出；不要解释，不要猜测看不清的内容。"
        )
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{mime_type};base64,{encoded}"
                            },
                        },
                        {"type": "text", "text": instruction},
                    ],
                }
            ],
            "temperature": 0,
        }
        payload, response_headers = await self.transport.request_json(
            "POST",
            self.endpoint.url,
            headers=self.endpoint.request_headers(),
            json_body=body,
            timeout=self.endpoint.timeout,
        )
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(
                "OCR 响应缺少识别文本",
                provider=self.provider,
                capability="ocr",
                request_id=_request_id(payload, response_headers),
            ) from exc
        if isinstance(content, list):
            markdown = "".join(
                str(part.get("text", ""))
                for part in content
                if isinstance(part, Mapping)
            )
        else:
            markdown = str(content or "")
        return OcrResult(
            markdown=markdown,
            blocks=markdown_to_ocr_blocks(markdown),
            model=str(payload.get("model") or self.model),
            request_id=_request_id(payload, response_headers),
            raw_metadata={"usage": payload.get("usage", {})},
        )
