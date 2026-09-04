"""입출력 — **`httpx` 뿐이다.**

`boto3` 도 자격증명도 없다. 부르는 쪽이 완전한 HTTP URL 을 주기 때문이다
(interface.md §2.2) — 그쪽이 `s3://` 를 우리가 볼 주소로 «펴서» 넘긴다.

    fetch(url)            GET  한 번        → 임시 파일
    put_dir(prefix, dir)  PUT  파일마다      → 프리픽스 밑에 «상대경로 그대로»

── 상대경로를 유지하는 이유 ────────────────────────────────────────
`document.json` 이 `assets/page_0001_img_001.png` 로 자기 그림을 가리킨다.
평평하게 올리면 그 링크가 전부 끊기고, 끊긴 사실은 **문서를 열어 봐야** 안다.

── SeaweedFS filer 의 업로드 ───────────────────────────────────────
filer 는 `PUT`(본문 그대로)과 `POST`(multipart) 를 모두 받는다. 여기서는 `PUT` 을
쓴다 — 상위 디렉터리를 알아서 만들고, 우리가 준 경로가 그대로 키가 된다.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import httpx

#: 큰 파일을 메모리에 올리지 않는다. 스캔 PDF 는 수백 MB 가 된다.
_CHUNK = 1 << 20


class StorageError(RuntimeError):
    """받아오지 못했거나 올리지 못했다. **조용히 넘기지 않는다** —
    산출물이 없는데 성공이라고 알리면 그 사실은 팩을 열어 봐야 안다."""


def fetch(url: str, into: Path, *, timeout: float = 300.0) -> Path:
    """`input_uri` 를 받아 `into` 에 놓는다. 파일 «하나»다.

    **적힌 것만 읽는다** — 저장소를 뒤져 「그럴듯한 이전 결과」를 찾지 않는다.
    """
    name = url.rstrip("/").rsplit("/", 1)[-1] or "input"
    target = into / name
    try:
        with httpx.stream("GET", url, timeout=timeout, follow_redirects=True) as response:
            response.raise_for_status()
            with target.open("wb") as fp:
                for chunk in response.iter_bytes(_CHUNK):
                    fp.write(chunk)
    except httpx.HTTPError as exc:
        raise StorageError(f"입력을 받지 못했다: {url} — {exc}") from exc
    return target


def put_dir(prefix: str, local: Path, *, timeout: float = 300.0) -> list[str]:
    """`local` 안의 모든 파일을 프리픽스 밑에 올린다. 올린 주소 목록을 돌려준다.

    **같은 자리에 두 번 써도 안전하다** — 부르는 쪽이 자리를 정해 주고
    재실행이 일어나기 때문이다 (`contracts/interface.md` §2.2).
    """
    base = prefix if prefix.endswith("/") else prefix + "/"
    uploaded: list[str] = []
    with httpx.Client(timeout=timeout) as client:
        for path in sorted(p for p in local.rglob("*") if p.is_file()):
            #: 상대경로를 그대로 키로 쓴다 — `assets/…` 가 살아 있어야 한다.
            key = path.relative_to(local).as_posix()
            url = base + key
            try:
                with path.open("rb") as fp:
                    response = client.put(url, content=fp)
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise StorageError(f"산출물을 올리지 못했다: {url} — {exc}") from exc
            uploaded.append(url)
    if not uploaded:
        raise StorageError(f"올릴 산출물이 없다: {local} — 파싱이 아무것도 안 냈다")
    return uploaded


def clear(path: Path) -> None:
    """임시 자리를 지운다. 안 지우면 컨테이너 디스크가 «조용히» 찬다."""
    shutil.rmtree(path, ignore_errors=True)


__all__ = ["StorageError", "clear", "fetch", "put_dir"]
