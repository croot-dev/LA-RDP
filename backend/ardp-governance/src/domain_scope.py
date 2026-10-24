"""저장된 부모 관계로 선택한 도메인과 하위 도메인을 조회한다."""

# UNION으로 방문한 코드를 중복 제거해 잘못된 순환 데이터에서도 조회가 끝난다.
# 요청 코드 자체에서 시작하므로 미등록·옛 코드도 기존처럼 정확 일치로 조회한다.
DOMAIN_SCOPE_SQL = """
    WITH RECURSIVE domain_scope(domain_cd) AS (
        SELECT %(domain_cd)s::text
        UNION
        SELECT child.domain_cd
          FROM ardp.gov_domain child
          JOIN domain_scope scope ON child.parent_cd = scope.domain_cd
         WHERE (CASE WHEN strpos(child.domain_cd, '-') = 0 THEN ''
                     ELSE split_part(child.domain_cd, '-', 1) END)
             = (CASE WHEN strpos(scope.domain_cd, '-') = 0 THEN ''
                     ELSE split_part(scope.domain_cd, '-', 1) END)
    )
    SELECT domain_cd FROM domain_scope
"""
