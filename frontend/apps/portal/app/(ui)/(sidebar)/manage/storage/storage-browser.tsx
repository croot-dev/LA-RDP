"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowUp, Download, File, Folder, Loader2, RefreshCw } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { detailOf, requestStorage } from "@/lib/api/client";

type Listing = {
  root: string;
  path: string;
  entries: { name: string; path: string; directory: boolean; size: number }[];
};

async function checked(response: Response) {
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    throw new Error(body ? detailOf(body) : `Storage 요청 실패 (${response.status})`);
  }
  return response;
}

export function StorageBrowser() {
  const [sourceUrl, setSourceUrl] = useState("");
  const [path, setPath] = useState("");
  const [input, setInput] = useState("");
  const [search, setSearch] = useState("");
  const [downloading, setDownloading] = useState(false);
  const [message, setMessage] = useState("");
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);

  const listing = useQuery({
    queryKey: ["storage", sourceUrl, path],
    enabled: Boolean(sourceUrl),
    queryFn: async ({ signal }): Promise<Listing> => {
      const response = await checked(
        await requestStorage(`entries?${new URLSearchParams({ url: sourceUrl, path })}`, signal),
      );
      return response.json();
    },
    retry: false,
  });
  const current = listing.data;
  const entries = [...(current?.entries ?? [])]
    .filter((entry) => entry.name.toLowerCase().includes(search.toLowerCase()))
    .sort((a, b) => Number(b.directory) - Number(a.directory) || a.name.localeCompare(b.name));

  function navigate(next: string) {
    setPath(next);
    setSearch("");
  }

  async function download() {
    if (!current) return;
    controller.current = new AbortController();
    setDownloading(true);
    setMessage(
      "하위 폴더를 포함해 ZIP을 준비하고 있습니다. 파일이 많으면 시간이 걸릴 수 있습니다.",
    );
    try {
      const response = await checked(
        await requestStorage(
          `archive?${new URLSearchParams({ url: sourceUrl, path: current.path })}`,
          controller.current.signal,
        ),
      );
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${current.path.split("/").filter(Boolean).at(-1) || "storage"}.zip`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
      setMessage("ZIP 준비가 완료되었습니다. 브라우저 다운로드 목록을 확인해 주세요.");
    } catch (error) {
      setMessage(
        controller.current?.signal.aborted ? "다운로드 요청을 취소했습니다." : detailOf(error),
      );
    } finally {
      setDownloading(false);
    }
  }

  return (
    <section className="bg-card space-y-4 rounded-xl border p-5">
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (downloading) return;
          const pasted = input
            .trim()
            .replace(/^["'`]+|["'`]+$/g, "")
            .trim();
          const markdown = pasted.match(/^\[[\s\S]*\]\((https?:\/\/[^\s]+)\)$/i);
          const next = (markdown?.[1] ?? pasted).replace(/^<|>$/g, "");
          if (!next) return;
          try {
            const address = new URL(next);
            if (
              !["http:", "https:"].includes(address.protocol) ||
              address.username ||
              address.password ||
              address.search ||
              address.hash
            ) {
              throw new Error("invalid URL");
            }
          } catch {
            setMessage("쿼리·프래그먼트·인증 정보가 없는 http(s) Filer 폴더 URL을 입력해 주세요.");
            return;
          }
          setInput(next);
          setSourceUrl(next);
          navigate("");
          setMessage("");
          if (next === sourceUrl && !path) void listing.refetch();
        }}
      >
        <div className="min-w-60 flex-1 space-y-2">
          <label htmlFor="storage-path" className="text-sm font-medium">
            Filer 폴더 URL
          </label>
          <Input
            id="storage-path"
            type="text"
            inputMode="url"
            required
            disabled={downloading}
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder="Filer 폴더의 전체 URL을 입력하세요"
          />
        </div>
        <Button type="submit" disabled={listing.isFetching || downloading || !input.trim()}>
          연결
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={!sourceUrl || listing.isFetching}
          onClick={() => void listing.refetch()}
          aria-label="새로고침"
        >
          <RefreshCw className="size-4" />
        </Button>
      </form>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={!current || current.path === current.root}
            onClick={() => navigate(current!.path.slice(0, current!.path.lastIndexOf("/")) || "/")}
          >
            <ArrowUp className="size-4" />
            상위 폴더
          </Button>
          <span className="text-muted-foreground break-all text-sm">{current?.path}</span>
        </div>
        <Button
          disabled={!current || downloading || listing.isFetching}
          onClick={() => void download()}
        >
          {downloading ? (
            <Loader2 className="size-4 animate-spin" />
          ) : (
            <Download className="size-4" />
          )}
          {downloading ? "ZIP 준비 중" : "현재 폴더 다운로드"}
        </Button>
      </div>
      <p className="text-muted-foreground text-xs">
        폴더 구조와 빈 폴더를 유지합니다. 한 번에 최대 10 GiB / 100,000개 항목까지 지원합니다.
      </p>
      {message && (
        <div role="status" className="bg-muted flex items-center gap-3 rounded-md p-3 text-sm">
          {message}
          {downloading && (
            <Button size="sm" variant="outline" onClick={() => controller.current?.abort()}>
              취소
            </Button>
          )}
        </div>
      )}
      {listing.isError && (
        <p role="alert" className="text-destructive text-sm">
          {detailOf(listing.error)}
        </p>
      )}
      <Input
        aria-label="현재 폴더 내 검색"
        placeholder="현재 폴더에서 이름 검색"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
      />
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>이름</TableHead>
            <TableHead>유형</TableHead>
            <TableHead className="text-right">크기</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {listing.isPending ? (
            <TableRow>
              <TableCell colSpan={3} className="py-12 text-center">
                {sourceUrl
                  ? "폴더를 불러오는 중입니다…"
                  : "Filer 폴더 URL을 입력하고 연결해 주세요."}
              </TableCell>
            </TableRow>
          ) : (
            entries.map((entry) => (
              <TableRow key={entry.path}>
                <TableCell>
                  {entry.directory ? (
                    <button
                      className="text-primary flex items-center gap-2 hover:underline"
                      onClick={() => navigate(entry.path)}
                    >
                      <Folder className="size-4 shrink-0" />
                      {entry.name}
                    </button>
                  ) : (
                    <span className="flex items-center gap-2">
                      <File className="text-muted-foreground size-4 shrink-0" />
                      {entry.name}
                    </span>
                  )}
                </TableCell>
                <TableCell className="text-muted-foreground">
                  {entry.directory ? "폴더" : "파일"}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {entry.directory ? "—" : `${entry.size.toLocaleString()} B`}
                </TableCell>
              </TableRow>
            ))
          )}
          {!listing.isPending && !listing.isError && entries.length === 0 && (
            <TableRow>
              <TableCell colSpan={3} className="text-muted-foreground py-12 text-center">
                {search ? "검색 결과가 없습니다." : "비어 있는 폴더입니다."}
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>
      {current && (
        <p className="text-muted-foreground text-xs">
          {entries.length.toLocaleString()}개 항목 · 다운로드에는 검색 결과와 관계없이 현재 폴더
          전체가 포함됩니다.
        </p>
      )}
    </section>
  );
}
