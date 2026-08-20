<#
  ADR 0004 — 구조 축소 적용 스크립트 (Windows / PowerShell)

  하는 일은 «이동»뿐이다. 지우지 않는다.
  삭제 대상은 전부 `_to_delete/` 아래로 옮기고, 확인은 사람이 한다.

  실행:
      cd D:\AIRDP\ardp-otel-seaweedfs\ardp
      pwsh -File tools/cleanup-adr-0004.ps1            # 실제 이동
      pwsh -File tools/cleanup-adr-0004.ps1 -DryRun    # 무엇이 움직이는지만 출력

  실행 «전»에 브랜치를 따는 것을 권한다:
      git switch -c chore/adr-0004-structure-reduction
#>

[CmdletBinding()]
param([switch]$DryRun)

$ErrorActionPreference = 'Stop'
$Root = (Get-Location).Path
$Trash = Join-Path $Root '_to_delete'

if (-not (Test-Path (Join-Path $Root 'pyproject.toml'))) {
  throw "리포 루트에서 실행한다 (pyproject.toml 이 보이지 않는다): $Root"
}

$moved = 0; $skipped = 0

function Move-Into-Trash {
  param([string]$Rel, [string]$As = $null)

  $src = Join-Path $Root $Rel
  if (-not (Test-Path $src)) { Write-Host "  건너뜀 (없음)  $Rel" -ForegroundColor DarkGray; $script:skipped++; return }

  $name = if ($As) { $As } else { Split-Path $Rel -Leaf }
  $dst  = Join-Path $Trash $name
  $i = 1
  while (Test-Path $dst) { $dst = Join-Path $Trash "$name.$i"; $i++ }

  Write-Host "  이동  $Rel  →  _to_delete/$(Split-Path $dst -Leaf)" -ForegroundColor Yellow
  if (-not $DryRun) {
    New-Item -ItemType Directory -Force -Path $Trash | Out-Null
    Move-Item -LiteralPath $src -Destination $dst
  }
  $script:moved++
}

# 목적지에 «이미 파일이 있으면» 그쪽이 이긴다.
# 이 스크립트가 돌기 전에 새 버전(lib/api.ts · layout.tsx · load.ts …)이
# frontend/web/ 에 먼저 들어와 있기 때문이다. 덮어쓰면 그것을 잃는다.
function Merge-Move {
  param([string]$Rel, [string]$DestRel)

  $src = Join-Path $Root $Rel
  if (-not (Test-Path $src)) { Write-Host "  건너뜀 (없음)  $Rel" -ForegroundColor DarkGray; $script:skipped++; return }

  $dst = Join-Path $Root $DestRel

  if (-not (Test-Path $dst)) {
    Write-Host "  이동  $Rel  →  $DestRel" -ForegroundColor Cyan
    if (-not $DryRun) {
      New-Item -ItemType Directory -Force -Path (Split-Path $dst -Parent) | Out-Null
      Move-Item -LiteralPath $src -Destination $dst
    }
    $script:moved++
    return
  }

  $srcIsDir = (Get-Item -LiteralPath $src).PSIsContainer
  if (-not $srcIsDir) {
    Write-Host "  건너뜀 (새 버전 있음)  $DestRel" -ForegroundColor DarkGray
    $script:skipped++
    return
  }

  # 디렉터리끼리 겹치면 «안으로 들어가서» 하나씩 합친다
  foreach ($child in Get-ChildItem -LiteralPath $src -Force) {
    Merge-Move "$Rel/$($child.Name)" "$DestRel/$($child.Name)"
  }
  if (-not $DryRun) {
    if (-not (Get-ChildItem -LiteralPath $src -Force)) { Remove-Item -LiteralPath $src -Force }
  }
}

if ($DryRun) { Write-Host "`n[DryRun] 아무것도 움직이지 않는다.`n" -ForegroundColor Magenta }

# ── 1. 고객/제품 오버레이 계층 ────────────────────────────────────
Write-Host "`n[1/6] product / customer" -ForegroundColor Green
Move-Into-Trash 'customer'
Move-Into-Trash 'product'

# ── 2. 설정 계층 (전역 .env 로 일원화) ────────────────────────────
Write-Host "`n[2/6] 설정 계층 → .env" -ForegroundColor Green
Move-Into-Trash 'config'
Move-Into-Trash 'backend/ardp-autoconfigure'
Move-Into-Trash 'tools/aot_registry.py'

# ── 3. 백엔드 모듈 ────────────────────────────────────────────────
Write-Host "`n[3/6] backend 모듈" -ForegroundColor Green
Move-Into-Trash 'backend/ardp-starter'
Move-Into-Trash 'backend/ardp-app-cli'
Move-Into-Trash 'backend/ardp-store-relational'
Move-Into-Trash 'backend/ardp-store-vector'
Move-Into-Trash 'backend/ardp-store-graph'
Move-Into-Trash 'backend/ardp-store-object'
Move-Into-Trash 'backend/ardp-extractor'
Move-Into-Trash 'backend/ardp-llm'
Move-Into-Trash 'backend/ardp-domain-agent'
Move-Into-Trash 'backend/ardp-runner'

# ── 4. 사라진 전제를 검사하던 테스트 ──────────────────────────────
#    test_02 · test_05 · test_11 은 «재작성» 대상이라 그대로 둔다.
Write-Host "`n[4/6] 전제가 사라진 테스트" -ForegroundColor Green
Move-Into-Trash 'tests/architecture/test_04_port_registry.py'
Move-Into-Trash 'tests/architecture/test_07_autoconfiguration.py'
Move-Into-Trash 'tests/architecture/test_10_product_overlay.py'
Move-Into-Trash 'tests/unit/test_product_overlay.py'
Move-Into-Trash 'tests/contract/test_port_conformance.py'
Move-Into-Trash 'tests/contract/test_object_store_s3.py'
Move-Into-Trash 'tests/e2e/test_cli_console.py'

# ── 5. 프론트 평탄화: apps/web/src/** → web/** ────────────────────
Write-Host "`n[5/6] frontend/apps/web/src → frontend/web" -ForegroundColor Green
# 새 설정과 새 코드(lib/api.ts · layout.tsx · 개요 페이지 · loader 두 개)는
# frontend/web/ 에 «이미» 들어와 있다. 겹치면 그쪽을 남기고 나머지만 합친다.
Merge-Move 'frontend/apps/web/src/app'        'frontend/web/app'
Merge-Move 'frontend/apps/web/src/components' 'frontend/web/components'
Merge-Move 'frontend/apps/web/src/features'   'frontend/web/features'

# ── 6. BFF 제거 ───────────────────────────────────────────────────
Write-Host "`n[6/6] BFF 제거" -ForegroundColor Green
Move-Into-Trash 'frontend/web/app/api'          'frontend-app-api'
Move-Into-Trash 'frontend/apps/web/src/server'  'frontend-server'
Move-Into-Trash 'frontend/web/features/product' 'frontend-features-product'
# 남은 apps/ 는 설정 파일 껍데기 — 새 설정은 frontend/web/ 에 이미 있다
Move-Into-Trash 'frontend/apps'                 'frontend-apps'

# ── 결과 ──────────────────────────────────────────────────────────
Write-Host "`n────────────────────────────────────────────" -ForegroundColor Green
Write-Host "  이동 $moved 건 · 건너뜀 $skipped 건"
if ($DryRun) { Write-Host "  (DryRun 이었다)" -ForegroundColor Magenta; exit 0 }

Write-Host @"

다음 순서:

  1. `_to_delete/` 안을 눈으로 확인한다. 되살릴 것이 있으면 지금 꺼낸다.
  2. 의존성 재설치         uv lock && uv sync --extra dev --extra orchestrator
                           cd frontend && pnpm install
  3. 남은 참조를 찾는다    git grep -n -E "ardp-(store|starter|runner|llm|extractor|domain-agent|autoconfigure|app-cli)|ARDP_PROFILE|application\.yaml|drizzle|ardp_ui"
  4. 재작성 대상 테스트    tests/architecture/test_02_config.py     (.env 단일 소스로)
                           tests/architecture/test_05_frontend_boundary.py (`ardp-app-api` 단일 주소로)
                           tests/architecture/test_11_observability.py     (대상: app-api)
  5. .env 를 만든다        cp .env.example .env   (make env)
  6. 확인 후 삭제          git rm -r --cached _to_delete && Remove-Item -Recurse -Force _to_delete

"@ -ForegroundColor Gray
