# docs/architecture — 아키텍처 «모델»

그림을 손으로 그리지 않는다. 여기 `.c4` 파일이 모델이고, 그림은 모델에서 뽑는다.
바뀌면 모델 한 곳을 고치고 모든 view 가 따라온다. 모델이 코드와 어긋나면
`tests/architecture/test_20_architecture_model.py` 가 이름을 대며 깨진다.

| 파일 | 무엇 |
|---|---|
| `spec.c4` | 어휘 — 요소 종류 · 태그(`ours` `outsourced` `missing` `notRunning`) · 관계 종류(`gateway` `execute` `callback` `reads` `owns` `decision`) |
| `model.c4` | 요소 — 컴포넌트 하나가 한 줄. 이름은 컴포넌트 이름과 같다 |
| `relations.c4` | 관계 — 화살표 하나가 계약 하나. `gateway` 의 technology 에 `ARDP_<이름>_URL` 을 적는다 |
| `views.c4` | 그림 — 무엇을 «골라» 보일지만. 요소를 다시 적지 않는다 |
| `deployment.c4` | 배포 — 개발서버에서 무엇이 어디서 뜨나 (compose 둘 · 호스트 프로세스) |

## 보는 법

```bash
make arch-dev     # http://localhost:5173 — 저장하면 바로 바뀐다
make arch-site    # 정적 사이트 → .export/site (아무 정적 서버로 연다)
make arch-png     # PNG → .export/png  (한 번: pnpm dlx playwright@1.60.0 install chromium)
```

VS Code 라면 확장 `likec4.likec4-vscode` 를 깔면 `.c4` 를 열었을 때 옆에 그림이 뜬다.

## 검사

```bash
make arch-model   # validate + .export/model.json
uv run pytest tests/architecture/test_20_architecture_model.py -q
```

test_20 이 대조하는 것 — 전부 «코드에서» 읽는다. 손으로 적은 표는 없다.

1. app-api 라우팅표(`gateway/config.py`) ↔ `gateway` 관계
2. 오케스트레이터 파이프라인 표(`stages/table.py`) ↔ `execute` 관계 (+ 짝이 되는 `callback`)
3. 루트 `docker-compose.yml` 의 services ↔ `deployment.c4` 의 appCompose
4. `#missing`(표면 없음)인 것이 compose 에 떠 있다고 그려져 있지 않은가

`.export/` 는 생성물이라 커밋하지 않는다. `make check` 가 `arch-model` 을 먼저 돌린다.
Node 가 없는 곳(CI 의 architecture 잡)에서는 test_20 이 skip 이다 — **미정:** CI 에 Node 를 넣을지.

## 남은 결정

- `pnpm dlx likec4@1.59.3` 로 고정해 부른다. 락파일이 없다. 자주 쓰게 되면 `docs/architecture/package.json` 이든 frontend 워크스페이스든 한 곳에 넣는다.
- 시퀀스 · 상태 기계는 여기 없다. `architecture.md` 의 mermaid 로 남는다 — LikeC4 는 구조, mermaid 는 흐름.
- Gitea 는 `.c4` 를 그리지 못한다. `architecture.md` 에서 링크하려면 PNG 를 커밋하거나 사이트를 띄운다. **미정.**
