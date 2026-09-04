# 손으로 불러 보기

> `ardp-app-orchestrator` 컴포넌트 문서 — 정본은 이 폴더(`docs/`)다.
> 여기는 명령과 그 명령이 무엇을 확인해 주는지를 적는다.

---

## 손으로 불러 보기

```bash
python -m src doctor    # 정의 로드 · Postgres · 스키마 · 컴포넌트별 health
python -m src demo      # 단계 한 장 — 담당 · 모듈 · 묶음 · 다음
python -m src status    # 살아 있는 run 의 수 — 콜백 유실의 유일한 신호
python -m src migrate   # ddl/*.sql 적용 + 카탈로그 갱신
python -m src serve     # 콜백 받는 문 (:3071)
```

**컴포넌트 없이 한 바퀴 돌려 보기:**

```bash
python tools/fake_processor.py 9101                 # 다른 터미널
python tools/fake_processor.py 9101 --busy          # 429 — attempt 가 안 올라야 한다
python tools/fake_processor.py 9101 --silent        # 콜백 유실 — 스윕이 잡아야 한다
python tools/fake_processor.py 9101 --runs parse    # 모듈 불일치 — doctor 가 빨개야 한다
python tools/fake_processor.py 9101 --quiet-runs    # /health 에 runs 를 안 싣는다
```

5단계를 통째로 돌려 보는 것은 `tests/contract/test_orchestrator_pipeline.py` 가
한다 — 가짜를 포트 4개로 띄우고 **실제 Postgres · 실제 HTTP** 로 한 바퀴 돈다.
인프라가 없으면 실패가 아니라 skip 이다.
