-- ══════════════════════════════════════════════════════════════════════
-- 카탈로그 중복 제거와 유니크 제약
-- ══════════════════════════════════════════════════════════════════════
--
-- 001 의 카탈로그 INSERT 에는 ON CONFLICT 가 없고, `migrate` 는 적용 기록 없이 매번
-- 전체 파일을 다시 돌렸다. compose 가 `up` 마다 `migrate` 를 실행하는 개발서버에서
-- 컴포넌트 7행이 13번 쌓여 91행, 모듈은 546행이 됐다 (2026-09-03). 그러면
-- `Transitions.module()` 이 같은 이름의 여러 줄 중 아무 것이나 집고, run 이 가리키는
-- module_id 와 어긋나 제출이 0건이 된다.
--
-- 두 가지를 한다. 이미 쌓인 중복은 이름마다 가장 작은 id 만 남기고 지운다. run 이
-- 가리키는 것은 언제나 첫 번째로 만들어진 행이라 그것을 남긴다. 그 뒤 유니크 인덱스를
-- 걸어 다시는 두 줄이 되지 못하게 한다. 001 을 고치지 않는 이유는 이미 적용된 파일이라서다.
--
-- 몇 번을 돌려도 결과가 같다. 지울 것이 없으면 0행이고 인덱스는 IF NOT EXISTS 다.

DELETE FROM ardp.component_module m
 USING ardp.component c
 WHERE c.component_id = m.component_id
   AND m.module_id <> (
       SELECT min(m2.module_id)
         FROM ardp.component_module m2
         JOIN ardp.component c2 ON c2.component_id = m2.component_id
        WHERE c2.component_nm = c.component_nm
          AND m2.module_nm = m.module_nm);

DELETE FROM ardp.component c
 WHERE c.component_id <> (
       SELECT min(component_id) FROM ardp.component WHERE component_nm = c.component_nm);

CREATE UNIQUE INDEX IF NOT EXISTS component_nm_key
    ON ardp.component (component_nm);

CREATE UNIQUE INDEX IF NOT EXISTS component_module_nm_key
    ON ardp.component_module (component_id, module_nm);
