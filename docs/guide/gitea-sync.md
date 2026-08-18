# Gitea 변경분 받아오기 — 내 작업이 워킹트리에 살아 있는 채로

> **상황** — Gitea 의 `main` 이 앞서 나갔다. 내 로컬에는 아직 커밋하지 않은 수정이 쌓여 있다.
> 「받으면 내 작업이 날아가지 않을까」가 이 문서가 없애려는 불안이다.
>
> **전제** — 원격은 Gitea 하나뿐이고 이름은 `origin` 이다.
> `http://10.240.1.10:3030/sslee/AIRDP.git`
>
> 기준 시점: **2026-08-18**. 아래 SHA·수치는 그날 실제로 실행해 확인한 값이다.

이 문서의 순서는 그대로 **작업 순서**다. 1→2→3 까지는 **저장소를 전혀 바꾸지 않는다.**
읽기만 해서 전모를 파악한 뒤, 4 에서 처음으로 손을 댄다.

---

## 0. 원칙 — `fetch` 는 안전하고, `pull` 은 아니다

| | 하는 일 | 내 파일 |
|---|---|---|
| `git fetch` | 서버 내용을 `origin/*` 에 **받아만** 둔다 | 안 건드린다 |
| `git pull` | fetch **+ 즉시 병합** | 건드린다 |

그래서 **`pull` 로 시작하지 않는다.** `fetch` 로 받아 두고, 무엇이 왔는지 다 본 다음,
병합은 내가 고른 시점에 따로 한다. 이 문서 전체가 그 분리 위에 서 있다.

```powershell
git fetch origin --prune
```

`--prune` 은 서버에서 지워진 브랜치의 `origin/*` 잔재를 정리한다. 붙여서 나쁠 일이 없다.

---

## 1. 무엇이 새로 왔는가

### 1.1 fetch 출력이 안 보이는 이유

fetch 는 **새로 받은 게 있을 때만** 출력한다. 이미 받아 둔 상태에서 다시 실행하면
아무 말 없이 끝난다 — 그게 「최신이다」라는 뜻이다. 놓친 출력은 이렇게 생겼다.

```
From http://10.240.1.10:3030/sslee/AIRDP
   f9d1114..700a6ce  main -> origin/main
```

### 1.2 그 출력을 놓쳤을 때 — 상태를 직접 묻는다

fetch 출력은 일회성이지만 상태는 언제든 다시 물을 수 있다.

```powershell
# 내가 실행한 fetch 의 기록. 원격 브랜치가 어디서 어디로 움직였는지 남아 있다
git reflog show origin/main
#   700a6ce refs/remotes/origin/main@{0}: fetch origin --prune: fast-forward
#   f9d1114 refs/remotes/origin/main@{1}: update by push

# 로컬과 원격의 격차 (왼쪽=내가 앞선 수, 오른쪽=원격이 앞선 수)
git rev-list --left-right --count HEAD...origin/main
#   0    5

# 받지 않고 서버 상태만 조회 — 로컬을 전혀 안 건드린다
git ls-remote --heads origin

# 실제로 받되 출력만 미리 본다
git fetch origin --dry-run
```

`ls-remote` 가 준 SHA 와 `git branch -rv` 의 `origin/main` SHA 가 같으면 최신,
다르면 받을 게 남았다는 뜻이다.

### 1.3 기준점을 «내 HEAD» 로 잡는다 — 여기가 함정이다

```powershell
git merge-base HEAD origin/main    # 공통 조상. 여기서는 1db90bb (= 내 HEAD)
git log  --oneline --graph 1db90bb..origin/main
git diff --stat            1db90bb..origin/main
```

기준점을 잘못 잡으면 숫자가 통째로 거짓말을 한다. 실제로 겪은 차이:

| 비교 구간 | 바뀐 파일 | 실제 의미 |
|---|---|---|
| `f9d1114..origin/main` | 282개 | ❌ **내 브랜치가 PR #1 로 이미 머지된 내용까지 포함**된 수 |
| `1db90bb..origin/main` | **90개** | ✅ 내가 아직 안 가진 순수 신규분 |

`f9d1114` 는 내 HEAD 의 부모라서 그럴듯해 보이지만, 내 커밋이 서버에 이미 반영돼 있으면
그 반영분을 「남이 한 변경」으로 잘못 세게 된다. **항상 `merge-base` 로 구한 값을 쓴다.**

### 1.4 커밋 수와 변경 커밋 수는 다르다

`origin/main` 이 5커밋 앞서 있었지만, 실제 변경을 담은 것은 2개뿐이었다.

| SHA | 무엇 |
|---|---|
| `4bf5a80` | 머지 커밋 (PR #1 — 내 브랜치) |
| `ffe381c` | **변경** — Update frontend configs |
| `2077f72` | 머지 커밋 (PR #2) |
| `ebed474` | **변경** — 코드스타일에서 코딩 컨벤션으로 패키지 역할 확장 |
| `700a6ce` | 머지 커밋 (PR #3) |

머지 커밋을 빼고 보려면:

```powershell
git log --oneline --no-merges 1db90bb..origin/main
```

---

## 2. 내 미커밋 변경과 충돌하는가 — 미리, 안전하게

가장 흔한 실수는 「일단 머지해 보고 충돌 나면 abort 한다」다. 그럴 필요가 없다.
**저장소를 한 글자도 바꾸지 않고** 충돌을 미리 계산할 수 있다.

```powershell
# 지금 워킹트리 상태를 커밋 객체로만 만든다.
# stash 와 달리 워킹트리도, stash 목록도 건드리지 않는다
$wip = git stash create

# 그 상태와 origin/main 의 «가상» 병합. 결과만 계산하고 파일은 안 쓴다
git merge-tree --write-tree --name-only $wip origin/main
```

`git stash create` 는 stash 를 **만들지 않는다.** 현재 상태를 담은 dangling 커밋의 SHA 만
돌려준다. 아무도 참조하지 않으므로 나중에 GC 가 알아서 치운다.

### 2.1 실제 결과 (2026-08-18)

```
CONFLICT (modify/delete): frontend/web/features/jobs/file-table.tsx
  deleted in origin/main and modified in <wip>
CONFLICT (modify/delete): frontend/web/features/jobs/source-step.tsx
  deleted in origin/main and modified in <wip>
Auto-merging frontend/apps/portal/features/jobs/load.ts
```

| 내 미커밋 변경 | 판정 |
|---|---|
| `frontend/web/features/jobs/load.ts` | ✅ **자동 병합** — rename 이 추적되어 `apps/portal/` 쪽으로 내 추가분이 따라갔다 |
| `frontend/web/features/jobs/file-table.tsx` | ⚠️ **CONFLICT (modify/delete)** |
| `frontend/web/features/jobs/source-step.tsx` | ⚠️ **CONFLICT (modify/delete)** |
| 백엔드·인프라 13개 (`Makefile`, `deploy/dagster/*`, `io_manager.py`, `pyproject.toml`, `uv.lock` …) | ✅ 충돌 없음 — 신규분이 안 건드린 파일 |
| `backend/ardp-app-api/src/ardp/app/api/settings.py` (untracked) | ✅ 영향 없음 — 원격에 같은 경로가 없다 |

> **untracked 파일은 이 검사에 안 담긴다.** `stash create` 가 추적 중인 파일만 담기 때문이다.
> 원격에 같은 경로가 새로 생겼는지는 따로 봐야 한다:
> `git ls-tree -r --name-only origin/main | Select-String "settings.py"`

### 2.2 `modify/delete` 가 무슨 뜻인가

「나는 고쳤는데 저쪽은 지웠다」다. Git 은 이걸 자동으로 정할 수 없다 — 지운 걸 살릴지,
내 수정을 버릴지는 사람만 안다.

여기서 이게 뜬 이유는 파일이 **이동이 아니라 삭제 후 재작성**이었기 때문이다.

| 파일 | 원격에서 일어난 일 | rename 감지 |
|---|---|---|
| `load.ts` | `web/` → `apps/portal/` 이동, 20줄 수정 | ✅ 됨 |
| `file-table.tsx` | 129줄 삭제 → 151줄 신규 작성 | ❌ 안 됨 |
| `source-step.tsx` | 237줄 삭제 → 261줄 신규 작성 | ❌ 안 됨 |

Git 의 rename 감지는 **내용 유사도**로 판단한다. 절반 이상 다시 쓰이면 별개 파일로 본다.
그래서 이 둘은 내가 넣은 수정을 새 `apps/portal/` 버전에 **손으로 옮겨야** 한다.

---

## 3. 전후 소스를 비교한다

### 3.1 Gitea 웹

저장소: `http://10.240.1.10:3030/sslee/AIRDP`

| 무엇 | URL |
|---|---|
| **내 커밋 ↔ 현재 main 통째로** | `/compare/1db90bb...main` |
| PR 단위 diff | `/pulls/2/files` · `/pulls/3/files` |
| 커밋 하나 | `/commit/ffe381c` · `/commit/ebed474` |
| 특정 시점의 파일 원본 | `/src/commit/1db90bb/frontend/web/features/jobs/file-table.tsx` |
| 최신 파일 원본 | `/src/branch/main/frontend/apps/portal/features/jobs/file-table.tsx` |
| 그 파일의 이력 | `/commits/branch/main/frontend/apps/portal/features/jobs/file-table.tsx` |

`compare/<기준>...<대상>` 이 Gitea 의 비교 문법이다. 브랜치명·태그·SHA 를 섞어 쓸 수 있다.

### 3.2 터미널

```powershell
# 경로가 바뀐 파일의 전 ↔ 후. <커밋>:<경로> 문법이라 경로가 달라도 비교된다
git diff 1db90bb:frontend/web/features/jobs/file-table.tsx `
         origin/main:frontend/apps/portal/features/jobs/file-table.tsx

# 내가 미커밋으로 뭘 고쳤는지 (원격과 무관하게)
git diff HEAD -- frontend/web/features/jobs/

# 원격 신규분 중 특정 영역만
git diff 1db90bb..origin/main -- frontend/packages/

# 커밋하지 않은 채로 원격 파일 내용만 꺼내 보기
git show origin/main:frontend/apps/portal/features/jobs/load.ts
```

---

## 4. 반영한다

여기서부터 저장소가 바뀐다. **1~3 을 끝내고 충돌 목록을 손에 쥔 뒤에** 들어온다.

### 4.1 먼저 미커밋 변경을 커밋한다

stash 보다 **커밋이 낫다.** stash 는 충돌이 나면 되돌리기가 번거롭지만, 커밋해 두면
언제든 그 지점으로 돌아갈 수 있다. 나중에 `git rebase -i` 로 정리하면 된다.

```powershell
git add -A
git commit -m "wip: 로컬 작업 저장 — origin/main 병합 전"
```

### 4.2 방식을 고른다

| 방식 | 명령 | 언제 |
|---|---|---|
| **merge** (권장) | `git merge origin/main` | 기본값. 충돌을 **한 번만** 겪는다 |
| rebase | `git rebase origin/main` | 히스토리를 선형으로 두고 싶을 때. 커밋 수만큼 충돌이 반복될 수 있다 |
| 새 브랜치 | `git switch -c <새이름> origin/main` 후 변경분 이식 | 기존 브랜치가 이미 머지돼 버려도 될 때 |

파일 이동이 섞인 신규분에는 **merge 가 맞다.** rebase 는 이동된 파일의 같은 충돌을
커밋마다 다시 만나게 한다.

### 4.3 충돌을 푼다

`modify/delete` 는 다른 충돌과 손놀림이 다르다. 파일 안에 `<<<<<<<` 표시가 **생기지 않는다.**
내 버전이 그대로 남아 있고, Git 은 「이걸 어쩔지 정하라」고만 말한다.

```powershell
git status                     # Unmerged paths 확인
```

옮길 내용을 먼저 확인한 뒤,

```powershell
# 내가 넣은 수정이 무엇이었는지
git diff 1db90bb..HEAD -- frontend/web/features/jobs/file-table.tsx

# 원격의 새 버전은 어떻게 생겼는지
git show origin/main:frontend/apps/portal/features/jobs/file-table.tsx
```

새 `apps/portal/` 파일에 그 수정을 손으로 옮긴 다음, 옛 경로를 지운다.

```powershell
git rm frontend/web/features/jobs/file-table.tsx
git rm frontend/web/features/jobs/source-step.tsx
git add frontend/apps/portal/features/jobs/
git commit                     # 병합 커밋 완성
```

### 4.4 되돌리기

병합 도중이라면 언제든:

```powershell
git merge --abort              # 병합 시작 전으로 완전 복귀
```

병합을 이미 커밋했다면 `git reflog` 로 직전 위치를 찾아 `git reset --hard <SHA>` 한다.
4.1 에서 커밋해 뒀기 때문에 잃을 게 없다.

### 4.5 병합 후 확인

프론트엔드 패키지 구조가 통째로 바뀌었으므로 락파일부터 다시 맞춘다.

```powershell
pnpm -C frontend install
make check
```

---

## 부록 — 저장소 루트의 `~/` 디렉터리

`~` 라는 이름의 디렉터리가 루트에 생겨 있고 안에 `.dagster/.telemetry/user_id.yaml` 이 들어 있다.
윈도우 셸이 `~` 를 홈 디렉터리로 펼치지 않아 **literal 경로**로 만들어진 것이다.
Dagster 텔레메트리 캐시일 뿐이라 지워도 무해하다.

```powershell
Remove-Item -LiteralPath '.\~' -Recurse -Force
```

`-LiteralPath` 가 아니면 PowerShell 이 `~` 를 홈 디렉터리로 펼쳐서 **엉뚱한 곳을 지운다.**
재발을 막으려면 `.gitignore` 에 `/~/` 를 넣는다.

---

## 요약 — 명령만

```powershell
git fetch origin --prune                                   # 1. 받아만 둔다
$base = git merge-base HEAD origin/main                    # 2. 기준점
git log --oneline --no-merges "$base..origin/main"         #    무엇이 왔나
git diff --stat "$base..origin/main"                       #    어디가 바뀌나
$wip = git stash create                                    # 3. 충돌 미리보기
git merge-tree --write-tree --name-only $wip origin/main   #    (저장소 안 바뀜)
git add -A; git commit -m "wip: ..."                       # 4. 내 작업 먼저 저장
git merge origin/main                                      #    반영
```
