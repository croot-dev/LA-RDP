# deploy/ — 실행되는 것

Kubernetes 만 담당한다. **상태 있는 것(DB · 스토리지)은 여기 없다** — `infra/` 를 본다.

```
deploy/
├── chart/       앱 3벌 (web · api · orchestrator) — 상시 구동
├── jobs/        작업 — 필요할 때 뜨고 끝나면 사라진다
└── values/      환경별 오버라이드
```

| | 상시 구동 (`chart/`) | 작업 (`jobs/`) |
|---|---|---|
| 무엇 | web · api · orchestrator | 파이프라인 실행 · 마이그레이션 · 모델 내려받기 |
| 수명 | 계속 | 끝나면 사라짐 |
| 자원 | 낮게 잡고 오토스케일 | 필요한 만큼 크게, 짧게 |

`config/application-<profile>.yaml` 의 `components.runner.binding: k8s` 가 켜지면
파이프라인 각 단계가 `jobs/pipeline-run.yaml` 을 템플릿으로 Job 을 띄운다.
`inprocess` 면 같은 코드가 프로세스 안에서 돈다. **파이프라인 코드는 차이를 모른다.**

차트는 한 벌이다. 새 환경·새 고객사는 `values/<이름>.yaml` 한 장이다.
이미지는 태그가 아니라 **digest** 로 참조한다.
