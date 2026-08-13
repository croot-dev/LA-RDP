"""테스트가 «실제로 조립된 컨텍스트»를 본다.

가짜 컨텍스트를 만들면 조립 규약(2단계 연결)이 검증되지 않는다.
격리는 실행마다 다른 run_id 로 한다 — 저장소는 진짜를 쓴다.

── 컴포지션 루트가 «여기» 있는 이유 ────────────────────────────────
`ardp-core` 는 구현을 만들 수 없다(규칙 1). 그래서 조립은 진입점마다 따로 있고,
지금 진입점은 테스트 하나뿐이다. 두 번째 진입점(오케스트레이터)이 실제로
생길 때 공용 자리로 옮긴다 — 그때가 되어야 «두 곳이 쓴다»는 근거가 생긴다.

── 등록되지 «않은» 것이 있다 ───────────────────────────────────────
`extractor` · `domain_agent` 는 외주 컨테이너의 몫이다(ADR 0004). 우리 리포에
구현이 없으므로 등록하지 않는다. 파싱·청킹·임베딩·분석을 요구하는 단계는
`ComponentMissing: 'extractor'` 로 멈춘다 — **그것이 정직한 상태다.**

가짜 구현을 끼워 초록으로 만들면 「수직 슬라이스가 검증됐다」와 「외주가 아직
안 붙었다」가 같은 초록으로 보이고, 그 둘의 구분은 납품 직전에야 드러난다.

`vector` · `graph` · `relational` 은 등록 대상이 아니라 **없어진 것**이다.
저장소는 개발 서버의 기성 제품이고, 파이프라인은 아티팩트만 낸다.
"""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from ardp.connector.adapters.seaweed import S3ObjectStore
from ardp.connector.local import LocalConnector
from ardp.core.context import Context
from ardp.governance.bundle import BundleGovernance
from ardp.packager.bundle import BundlePackager

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def object_store() -> S3ObjectStore:
    store = S3ObjectStore()
    try:
        store.ensure_bucket()
    except Exception as exc:  # noqa: BLE001 — 어떤 연결 실패든 «없는 것»으로 본다
        pytest.skip(f"오브젝트 스토리지에 닿지 못했다 ({type(exc).__name__}) — make infra-up")
    return store


@pytest.fixture(scope="session")
def ctx(object_store) -> Context:
    """**실제 부팅 경로 그대로.** 등록부를 채우고 연결 단계를 한 번 돈다."""
    context = Context(
        beans={
            "object": object_store,
            "connector": LocalConnector(root=REPO / "seed"),
            # `strict=False` — 정책 번들의 출처(product/governance/policy.yaml)가
            # ADR 0004 로 사라졌다. strict 로 두면 조립 자체가 죽어 수집까지 못 본다.
            "governance": BundleGovernance(strict=False),
            "packager": BundlePackager(pretty=True, publish_prefix="datapacks"),
        },
        env={
            # 엔진 신원. 실제 값은 빌드가 넣는다 — 지금은 «측정되지 않았다»가 정직하다.
            "app.engine_digest": f"test-{uuid.uuid4().hex[:8]}",
        },
    )
    return context.bind()
