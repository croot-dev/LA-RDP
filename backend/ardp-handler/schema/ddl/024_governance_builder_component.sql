-- ══════════════════════════════════════════════════════════════════════
-- 024 — governance-builder 를 카탈로그에 올린다 (2026-11-23)
-- ══════════════════════════════════════════════════════════════════════
--
--     9  ardp-governance-builder   outsourced   모듈 없음
--
-- 문서에서 governance 용어 · 지식을 뽑아 LanceDB 에 쓰는 외주 이미지다. domain-context 가
-- 그 표를 `GOVERNANCE_PATH` 에서 읽는다. 컴포넌트 목록(`stages/table.py` `COMPONENT_NAMES`)과
-- 이 표가 같아야 해서 행을 하나 둔다.
--
-- ── 모듈을 넣지 않는 이유 ───────────────────────────────────────────
-- 이 이미지는 execute · 콜백이 아니라 execute · status 조회 · cancel 로 일한다
-- (`/v1/knowledge_build/*`). 오케스트레이터는 콜백으로만 결과를 받으므로 지금은
-- 부를 수 없다. 모듈 행은 「우리가 부를 수 있는 모듈」이라(001) 비워 둔다.
-- 카탈로그 조회는 모듈을 거쳐 조인하므로 이 행은 파이프라인 · 화면 카드에 나타나지 않는다.
--
-- 번호는 지정하지 않는다 — 시퀀스가 다음 번호를 준다. 산출물 경로에 쓰일 run 이 없어서
-- 014 처럼 순서를 맞출 이유가 없다. 두 번 돌아도 결과가 같다.

INSERT INTO ardp.orc_component (component_nm, owner, description)
VALUES ('ardp-governance-builder', 'outsourced',
        'governance 용어 · 지식 생성 — 문서에서 뽑아 LanceDB 에 쓴다. domain-context 가 읽는다')
ON CONFLICT (component_nm) DO NOTHING;
