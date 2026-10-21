"""Read-only Filer browser and recursive ZIP downloads served directly by app-api."""

from __future__ import annotations

import json
import tempfile
import zipfile
from pathlib import PurePosixPath
from urllib.parse import quote, unquote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Filer:
    def __init__(self, base: str):
        parsed = urlsplit(base)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.netloc
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "쿼리·프래그먼트·인증 정보가 없는 http(s) Filer 폴더 URL을 입력해 주세요."
            )
        self.origin = f"{parsed.scheme}://{parsed.netloc}"
        self.root = self.path(unquote(parsed.path).rstrip("/") or "/")
        self.opener = build_opener(NoRedirect())

    @staticmethod
    def path(value: str) -> PurePosixPath:
        if not value.startswith("/"):
            raise ValueError("절대 경로를 입력해 주세요.")
        for part in value.split("/")[1:]:
            if (
                part in (".", "..")
                or any(c in part for c in '\\:<>"|?*')
                or any(ord(c) < 32 for c in part)
                or part.endswith((" ", "."))
                or part.split(".")[0].upper()
                in {
                    "CON",
                    "PRN",
                    "AUX",
                    "NUL",
                    *(f"COM{i}" for i in range(1, 10)),
                    *(f"LPT{i}" for i in range(1, 10)),
                }
            ):
                raise ValueError("지원하지 않는 파일 경로입니다.")
        return PurePosixPath(value)

    def resolve(self, value: str) -> PurePosixPath:
        path = self.path(value)
        if not path.is_relative_to(self.root):
            raise ValueError("입력한 Storage 루트 밖의 경로입니다.")
        return path

    def open(self, path: PurePosixPath, query: str = ""):
        return self.opener.open(
            Request(
                self.origin + quote(str(path), safe="/") + query,
                headers={"Accept": "application/json"} if query else {},
            ),
            timeout=60,
        )

    def entries(self, directory: PurePosixPath):
        cursor = ""
        seen = set()
        while True:
            params = {"limit": 1000, "lastFileName": cursor}
            with self.open(
                directory, ("" if str(directory) == "/" else "/") + "?" + urlencode(params)
            ) as response:
                listing = json.load(response)
            if not isinstance(listing, dict) or "Entries" not in listing:
                raise ValueError("Filer 폴더 응답이 아닙니다.")
            for entry in listing["Entries"] or []:
                path = self.resolve(entry["FullPath"])
                if path.parent != directory or path == directory or entry.get("SymlinkTarget"):
                    raise ValueError("잘못된 경로 또는 심볼릭 링크가 포함되어 있습니다.")
                yield {
                    "path": str(path),
                    "name": path.name,
                    "directory": bool(int(entry.get("Mode", 0)) & (1 << 31)),
                    "size": entry.get("FileSize", 0),
                }
            if not listing.get("ShouldDisplayLoadMore"):
                return
            cursor = listing.get("LastFileName")
            if not cursor or cursor in seen:
                raise ValueError("폴더 목록 페이지가 진행되지 않습니다.")
            seen.add(cursor)

    def archive(self, root: PurePosixPath):
        # Disk-backed: file contents never accumulate in server memory.
        output = tempfile.TemporaryFile()
        try:
            with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                pending = [root]
                count = total = 0
                while pending:
                    directory = pending.pop()
                    for entry in self.entries(directory):
                        count += 1
                        if count > 100_000:
                            raise ValueError(
                                "한 번에 최대 100,000개 항목을 다운로드할 수 있습니다."
                            )
                        path = PurePosixPath(entry["path"])
                        name = path.relative_to(root).as_posix()
                        if entry["directory"]:
                            archive.writestr(name + "/", b"")
                            pending.append(path)
                            continue
                        size = 0
                        with (
                            self.open(path) as source,
                            archive.open(name, "w", force_zip64=True) as target,
                        ):
                            while chunk := source.read(1024 * 1024):
                                size += len(chunk)
                                total += len(chunk)
                                if total > 10 * 1024**3:
                                    raise ValueError(
                                        "한 번에 최대 10 GiB를 다운로드할 수 있습니다."
                                    )
                                target.write(chunk)
                        if size != entry["size"]:
                            raise ValueError(
                                f"파일 크기가 변경되었습니다: {name}. 다시 시도해 주세요."
                            )
            output.seek(0)
            return output
        except BaseException:
            output.close()
            raise


def build_storage_router() -> APIRouter:
    router = APIRouter(prefix="/storage", tags=["storage"])

    @router.get("/entries")
    def entries(url: str, path: str | None = None):
        try:
            client = Filer(url)
            directory = client.resolve(path) if path else client.root
            return {
                "root": str(client.root),
                "path": str(directory),
                "entries": list(client.entries(directory)),
            }
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(400, str(exc)) from exc
        except OSError as exc:
            raise HTTPException(502, "Storage에 연결할 수 없거나 경로를 읽을 수 없습니다.") from exc

    @router.get("/archive")
    def archive(url: str, path: str):
        try:
            client = Filer(url)
            directory = client.resolve(path)
            output = client.archive(directory)
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(400, str(exc)) from exc
        except OSError as exc:
            raise HTTPException(502, "Storage 다운로드에 실패했습니다.") from exc

        def chunks():
            try:
                while chunk := output.read(1024 * 1024):
                    yield chunk
            finally:
                output.close()

        filename = quote((directory.name or "storage") + ".zip", safe="")
        return StreamingResponse(
            chunks(),
            media_type="application/zip",
            background=BackgroundTask(output.close),
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
                "Cache-Control": "no-store",
            },
        )

    return router
