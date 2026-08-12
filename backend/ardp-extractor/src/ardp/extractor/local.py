"""extractor.local — ExtractorPort 의 한 구현. **모델 없이 결정적으로 동작한다.**

`autoconfigure` 가 이 모듈의 «유일한 공개 진입점»이다.

── 왜 «가짜»가 아니라 하나의 구현인가 ──────────────────────────────
테스트용 fake 로 두면 프로덕션 경로와 다른 코드가 되고, 그 차이가 나중에 버그로
돌아온다. 이 구현은 `onnx` 와 «같은 계약»을 만족한다 — 같은 임베딩 차원,
같은 정규화, 같은 인터페이스. 다른 것은 벡터를 만드는 방법뿐이다.

해시 기반 특성 투영(feature hashing)은 의미를 담지 못한다. 대신

    · 모델 파일도 GPU 도 네트워크도 필요 없다
    · **완전히 결정적이다** — 같은 텍스트는 언제나 같은 벡터
    · 계약 위반(차원 불일치·정규화 누락)을 그대로 드러낸다

계보와 재현성을 검증하려면 오히려 이 편이 낫다. 같은 입력에 다른 출력이 나오면
그것은 파이프라인의 버그이지 모델의 변덕이 아니다.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Any

from ardp.autoconfigure import conditional_on_property
from ardp.core.domain import Chunk, Embedding, ParsedDocument

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$", re.MULTILINE)
_WHITESPACE = re.compile(r"\s+")
_TOKEN = re.compile(r"[0-9A-Za-z가-힣]+")


class LocalExtractor:
    """파싱 → 청킹 → 임베딩. 세 단계가 «한 책임 사슬»이라 한 포트에 있다."""

    name = "local"

    def __init__(self, dimension: int, chunk_chars: int, overlap: int, contract: dict) -> None:
        self.dimension = dimension
        self._chunk_chars = chunk_chars
        self._overlap = overlap
        self._contract = contract
        self.model_version = f"local-hash-{dimension}"

    @property
    def embedding_contract(self) -> dict[str, Any]:
        """선언된 계약. 자산 체크가 «실제 산출»과 이것을 비교한다."""
        return dict(self._contract)

    # ── 파싱 ─────────────────────────────────────────────────────────
    def parse(self, document: dict[str, Any]) -> ParsedDocument:
        text = str(document.get("text", ""))
        headings = _HEADING.findall(text)
        return ParsedDocument(
            source_id=str(document.get("source_id", "")),
            title=(headings[0][1] if headings else str(document.get("source_id", ""))).strip(),
            sections=tuple({"level": len(h), "title": t.strip()} for h, t in headings),
            text=text,
            language="ko" if re.search(r"[가-힣]", text) else "en",
        )

    # ── 청킹 ─────────────────────────────────────────────────────────
    def chunk(self, parsed: dict[str, Any]) -> list[Chunk]:
        text = _WHITESPACE.sub(" ", str(parsed.get("text", ""))).strip()
        source_id = str(parsed.get("source_id", ""))
        if not text:
            return []

        chunks: list[Chunk] = []
        stride = max(1, self._chunk_chars - self._overlap)
        for ordinal, start in enumerate(range(0, len(text), stride)):
            body = text[start : start + self._chunk_chars]
            if not body.strip():
                continue
            chunks.append(
                Chunk(
                    chunk_id=f"{source_id}#{ordinal}",
                    source_id=source_id,
                    ordinal=ordinal,
                    text=body,
                    char_start=start,
                    char_end=min(start + self._chunk_chars, len(text)),
                    section=str(parsed.get("title", "")),
                )
            )
            if start + self._chunk_chars >= len(text):
                break
        return chunks

    # ── 임베딩 ───────────────────────────────────────────────────────
    def embed(self, chunks: list[dict[str, Any]]) -> list[Embedding]:
        return [
            Embedding(
                chunk_id=str(c.get("chunk_id", "")),
                vector=self._vector(str(c.get("text", ""))),
                dimension=self.dimension,
                normalization=str(self._contract.get("normalization", "l2")),
                model=self.model_version,
            )
            for c in chunks
        ]

    def _vector(self, text: str) -> tuple[float, ...]:
        """feature hashing + L2 정규화. 정규화는 계약이므로 «선택»이 아니다."""
        acc = [0.0] * self.dimension
        for token in _TOKEN.findall(text.lower()):
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            acc[index] += sign
        norm = math.sqrt(sum(v * v for v in acc))
        if norm == 0.0:
            return tuple(acc)
        return tuple(round(v / norm, 6) for v in acc)


@conditional_on_property("components.extractor.binding", having_value="local")
def autoconfigure(props: dict[str, Any]) -> LocalExtractor:
    """조건을 만족할 때만 호출된다. props 는 이 컴포넌트의 설정 서브트리다."""
    contract = dict(props.get("embedding", {}))
    return LocalExtractor(
        dimension=int(contract.get("dimension", 384)),
        chunk_chars=int(props.get("chunk_chars", 1200)),
        overlap=int(props.get("chunk_overlap", 120)),
        contract=contract,
    )
