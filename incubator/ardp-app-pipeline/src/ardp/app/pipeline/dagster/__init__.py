"""Dagster 배선 — 파일 하나에 한 가지(op+job, 센서, 스케줄) 하나씩.

  · `session.py`      op·센서가 공유하는 세션 조립 (하나뿐이라 안 쪼갠다)
  · `jobs/`            단계 하나 = 파일 하나. op + job을 같이 담는다 (1:1이라서)
  · `sensors/`         센서 하나 = 파일 하나. 일감이 있을 때만 job을 띄운다
  · `schedules/`       백업 크론 하나 = 파일 하나. 콜백 유실 대비
  · `definitions.py`   진입점. `Definitions` 조립만 한다, 로직 없음

이 패키지 전체가 이 모듈에서 dagster 를 아는 곳이다. 나머지(`state.py` ·
`uri.py` · `settings.py` · `lineage.py` · `adapters/` · `stages/`)는 평범한
파이썬이라 엔진 없이 테스트되고, 엔진을 바꾸면 이 폴더만 버리면 된다.

`jobs/` 아래 모든 파일만 `from __future__ import annotations` 를 안 쓴다 —
Dagster 가 op 의 `context` 파라미터 타입힌트를 런타임에 읽어 검증하는데,
지연 평가되면 문자열이 와서 「Cannot annotate context parameter」로 죽는다.
"""
