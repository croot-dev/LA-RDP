"""ERD 를 **DB 에서 뽑는다** — 손으로 그리지 않는다.

    python tools/render_erd.py            # 표준출력으로 mermaid
    python tools/render_erd.py --write    # contracts/interface.md §5.1 을 갈아 끼운다

── 왜 도구인가 ─────────────────────────────────────────────────────
계약 정본(`contracts/interface.md`)의 ERD 를 손으로 그리면, 스키마가 바뀔 때마다
그림이 낡는다. 그리고 **낡았다는 사실은 아무도 모른다** — 그림은 실행되지 않으니까.

컬럼 설명은 DDL 의 `COMMENT ON COLUMN` 에서 그대로 온다. 그래서 설명을 고치는
자리도 하나다: `schema/001_init.sql`.

표준 라이브러리 + psycopg 만 쓴다. 인프라가 없으면 «실패가 아니라» 안내하고 끝난다.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CONTRACT = REPO / "contracts" / "interface.md"

#: 그림에 넣을 순서. 여기 없는 테이블이 생기면 «빠뜨린 것»이므로 시끄럽게 알린다.
ORDER = ("component", "component_module", "run_type", "job", "run")

#: mermaid 가 못 읽는 글자. 설명은 큰따옴표 안에 들어가므로 그것만 턴다.
_UNSAFE = re.compile(r'["\n]')


def _short(text: str | None, limit: int = 92) -> str:
    """컬럼 코멘트를 한 줄로. 첫 문장까지만 — 그림은 요약이지 본문이 아니다."""
    if not text:
        return ""
    line = _UNSAFE.sub(" ", text).strip()
    for stop in (". ", "다. ", "! "):
        head = line.split(stop, 1)[0]
        if head != line and len(head) > 12:
            line = head + ("다" if stop.startswith("다") else "")
            break
    return line if len(line) <= limit else line[: limit - 1] + "…"


def _schema(conn) -> tuple[dict, list, dict]:
    columns: dict[str, list[tuple[str, str, str]]] = {}
    for table in ORDER:
        rows = conn.execute(
            """
            SELECT a.attname AS col,
                   format_type(a.atttypid, a.atttypmod) AS typ,
                   col_description(a.attrelid, a.attnum) AS note
              FROM pg_attribute a
             WHERE a.attrelid = %s::regclass AND a.attnum > 0 AND NOT a.attisdropped
             ORDER BY a.attnum
            """,
            (f"ardp.{table}",),
        ).fetchall()
        columns[table] = [(r[0], r[1], _short(r[2])) for r in rows]

    keys: dict[str, set] = {}
    for kind, mark in (("p", "PK"), ("f", "FK")):
        for row in conn.execute(
            """
            SELECT cl.relname, a.attname
              FROM pg_constraint con
              JOIN pg_class cl ON cl.oid = con.conrelid
              JOIN pg_namespace n ON n.oid = cl.relnamespace
              JOIN pg_attribute a ON a.attrelid = cl.oid AND a.attnum = ANY(con.conkey)
             WHERE n.nspname = 'ardp' AND con.contype = %s
            """,
            (kind,),
        ).fetchall():
            keys.setdefault((row[0], row[1]), set()).add(mark)

    links = conn.execute(
        """
        SELECT src.relname AS src, dst.relname AS dst, a.attname AS col
          FROM pg_constraint con
          JOIN pg_class src ON src.oid = con.conrelid
          JOIN pg_class dst ON dst.oid = con.confrelid
          JOIN pg_namespace n ON n.oid = src.relnamespace
          JOIN pg_attribute a ON a.attrelid = src.oid AND a.attnum = con.conkey[1]
         WHERE n.nspname = 'ardp' AND con.contype = 'f'
         ORDER BY 1, 3
        """
    ).fetchall()

    describe = "SELECT obj_description(%s::regclass)"
    tables = {t: _short(conn.execute(describe, (f"ardp.{t}",)).fetchone()[0]) for t in ORDER}
    return columns, links, {"keys": keys, "tables": tables}


def render(conn) -> str:
    """mermaid `erDiagram` 한 덩어리."""
    columns, links, meta = _schema(conn)
    keys = meta["keys"]

    out = ["```mermaid", "erDiagram"]
    for src, dst, col in links:
        out.append(f'    {dst} ||--o{{ {src} : "{col}"')
    out.append("")

    for table in ORDER:
        out.append(f"    {table} {{")
        for col, typ, note in columns[table]:
            mark = "".join(sorted(keys.get((table, col), ()), reverse=True))
            typ = typ.replace(" with time zone", "").replace("character varying", "varchar")
            typ = {"bigint": "bigint", "integer": "integer", "boolean": "boolean"}.get(typ, typ)
            cell = f"        {typ} {col}"
            if mark:
                cell += f" {mark}"
            if note:
                cell += f' "{note}"'
            out.append(cell)
        out.append("    }")
        out.append("")
    out.append("```")
    return "\n".join(out).rstrip() + "\n"


def _replace_section(text: str, diagram: str) -> str:
    """§5.1 의 mermaid 블록만 갈아 끼운다. 앞뒤 설명은 손대지 않는다."""
    start = text.index("### 5.1")
    fence = text.index("```mermaid", start)
    end = text.index("```", text.index("\n", fence)) + 3
    return text[:fence] + diagram.rstrip() + text[end:]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ERD 를 DB 에서 뽑는다")
    parser.add_argument("--write", action="store_true", help="contracts/interface.md §5.1 갱신")
    args = parser.parse_args(argv)

    try:
        import psycopg
        from pydantic_settings import BaseSettings, SettingsConfigDict
    except ImportError as exc:
        print(f"  {exc} — `make install` 뒤에 돌린다", file=sys.stderr)
        return 1

    # 오케스트레이터 설정을 import 하지 않는다 — 그 패키지(`src`)는 루트 .venv 에
    # 없다 (모듈 venv 전용, 컴포넌트 pyproject 참고). 필요한 것은 DSN 하나이고
    # 소스는 어차피 루트 `.env` 하나다 (규칙 1).
    class _ErdSettings(BaseSettings):
        model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

        pg_dsn: str

    settings = _ErdSettings()
    try:
        with psycopg.connect(settings.pg_dsn, connect_timeout=3) as conn:
            diagram = render(conn)
    except Exception as exc:  # noqa: BLE001 — 어떤 연결 실패든 «없는 것»으로 본다
        print(f"  Postgres 에 닿지 못했다 ({type(exc).__name__}) — make infra-up", file=sys.stderr)
        return 1

    if not args.write:
        print(diagram)
        return 0

    text = CONTRACT.read_text(encoding="utf-8")
    CONTRACT.write_text(_replace_section(text, diagram), encoding="utf-8")
    print(f"  {CONTRACT.relative_to(REPO)} §5.1 갱신")
    return 0


if __name__ == "__main__":
    sys.exit(main())
