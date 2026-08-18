"""외부 경계를 다루는 것들 — DB · 오브젝트 스토리지 · 소스 · 배포 목적지 · 외주 컴포넌트.

`ardp-connector` 의 `adapters/` 와 같은 자리다 (postgres · filesystem · seaweed).
여기 없는 것은 «순수 파이썬» 이라 인프라 없이 테스트된다 — `state.py` · `uri.py` ·
`lineage.py` · `stages/runner.py` 가 그렇다.
"""
