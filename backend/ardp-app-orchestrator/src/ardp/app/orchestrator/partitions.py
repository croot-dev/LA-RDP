"""파티션 — **«무엇을 다시 처리할지»의 단위.**

파티션이 없으면 모든 실행이 전량 재처리다. 문서가 10만 건이 되는 순간
어제 들어온 200건 때문에 10만 건을 다시 임베딩하게 된다. 비용도 시간도 감당이 안 된다.

── 왜 두 축인가 ────────────────────────────────────────────────────
    날짜   언제 들어온 문서인가   → 증분 처리의 단위
    원천   어느 커넥터에서 왔나   → 한 원천이 죽어도 나머지는 돈다

둘을 곱한 것이 재처리 단위다. "어제, LIG 원천만 다시" 가 한 번의 백필이 된다.

── 원천 목록을 코드에 굽지 않는다 ──────────────────────────────────
고객사마다 원천이 다르다. `product/` · `customer/` 가 소유한 사실이므로
`DynamicPartitionsDefinition` 으로 «런타임에 등록»한다.
센서가 새 원천을 발견하면 파티션을 추가한다 (sensors.py).
"""

from __future__ import annotations

import dagster as dg

#: 증분의 시간 축. 시작일은 «데이터의 사실»이지 코드의 사실이 아니므로 설정에서 온다.
daily = dg.DailyPartitionsDefinition(start_date="2026-01-01", timezone="Asia/Seoul")

#: 원천 축. 고객사마다 다르므로 코드에 목록을 굽지 않는다.
sources = dg.DynamicPartitionsDefinition(name="sources")

#: 실제 재처리 단위 = 날짜 × 원천.
document_partitions = dg.MultiPartitionsDefinition({"date": daily, "source": sources})

#: 한 번의 백필이 파티션 하나씩 도는 것을 막는다. 30일치를 한 런으로 묶는다.
BACKFILL_POLICY = dg.BackfillPolicy.multi_run(max_partitions_per_run=30)
