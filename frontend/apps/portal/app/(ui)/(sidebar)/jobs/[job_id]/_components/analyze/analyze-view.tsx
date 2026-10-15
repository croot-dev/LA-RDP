"use client";

import { useQuery } from "@tanstack/react-query";
import { Info, Maximize2, Minimize2, PanelLeftClose, PanelLeftOpen, RefreshCw } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ErrorRetry } from "@/components/ardp/error-retry";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { Skeleton } from "@/components/ui/skeleton";
import { lineageDocumentQueryOptions, lineageDocumentsQueryOptions } from "@/lib/queries/lineage";
import { cn } from "@/lib/utils";

import { Explorer } from "./explorer";
import { LineageCanvas } from "./lineage/lineage-canvas";
import { toDocumentView } from "./model";
import { RunDetail } from "./run-detail";

/** 목록 한 쪽의 문서 수. 문서마다 `lineage_info` 가 실려 응답이 커서 작게 둠 */
const PAGE_SIZE = 10;

/** {@link AnalyzeView} 의 props. */
export interface AnalyzeViewProps {
  jobId: number;
}

function pageOf(value: string | null): number {
  const page = Number(value);
  return Number.isSafeInteger(page) && page > 0 ? page : 1;
}

/**
 * Analyze 작업 영역. 접을 수 있는 목록과 캔버스, 높이를 조절하는 하단 상세.
 *
 * @remarks
 * 선택·검색·페이지는 URL(`doc` · `run` · `q` · `page`)에 두어 새로고침·링크 공유 시 복원.
 * 다른 검색 파라미터는 보존. `doc` 이 없으면 목록의 첫 문서를 선택한 것으로 보고 URL 에
 * 쓰지 않음. 검색·페이지를 바꾸면 `doc` 을 지워 새 목록의 첫 문서로 이동하고, 직접 링크의
 * `doc` 이 현재 페이지에 없으면 그 문서만 따로 조회. Relation은 데이터 계약이 준비될 때까지
 * 빈 상태를 표시한다. 모드를 전환해도 Lineage 캔버스는 유지한다.
 */
export function AnalyzeView({ jobId }: AnalyzeViewProps) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const q = params.get("q") ?? "";
  const page = pageOf(params.get("page"));
  const docId = params.get("doc");
  const runId = params.get("run");

  const update = useCallback(
    (patch: Record<string, string | null>) => {
      const next = new URLSearchParams(params.toString());
      for (const [key, value] of Object.entries(patch)) {
        if (value) next.set(key, value);
        else next.delete(key);
      }
      const search = next.toString();
      router.replace(search ? `${pathname}?${search}` : pathname, { scroll: false });
    },
    [params, pathname, router],
  );

  const [search, setSearch] = useState(q);
  useEffect(() => {
    if (search === q) return;
    const timer = setTimeout(() => update({ q: search, page: null, doc: null, run: null }), 300);
    return () => clearTimeout(timer);
  }, [search, q, update]);

  const list = useQuery(lineageDocumentsQueryOptions(jobId, { q, page, size: PAGE_SIZE }));
  const documents = list.data?.documents ?? [];
  const listed = docId ? documents.find((item) => item.source_id === docId) : documents[0];
  const direct = useQuery({
    ...lineageDocumentQueryOptions(jobId, docId ?? ""),
    enabled: Boolean(docId) && list.isSuccess && !list.isPlaceholderData && !listed,
  });
  const selected = listed ?? direct.data?.document ?? null;
  const view = useMemo(() => (selected ? toDocumentView(selected) : null), [selected]);
  const selectedRun = view ? (view.runs.find((run) => run.runId === runId) ?? view.runs[0]) : null;
  const edgesTruncated = Boolean(list.data?.edges_truncated || direct.data?.edgesTruncated);
  const [mode, setMode] = useState<"lineage" | "relation">("lineage");
  const [listOpen, setListOpen] = useState(true);
  const [expanded, setExpanded] = useState(false);
  const workspace = useRef<HTMLElement>(null);

  useEffect(() => {
    const sync = () => setExpanded(document.fullscreenElement === workspace.current);
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);

  const [expandError, setExpandError] = useState(false);
  async function toggleExpanded() {
    try {
      setExpandError(false);
      if (document.fullscreenElement === workspace.current) await document.exitFullscreen();
      else await workspace.current?.requestFullscreen();
    } catch {
      setExpandError(true);
    }
  }

  const selectRun = (next: string) => {
    if (!view) return;
    update({ doc: view.id, run: next });
  };

  return (
    <section
      ref={workspace}
      aria-label="Analyze 작업 영역"
      className={cn(
        "bg-card flex h-[clamp(640px,calc(100dvh-120px),1400px)] min-w-0 flex-col overflow-hidden rounded-xl border",
        expanded && "h-dvh w-screen rounded-none",
      )}
    >
      <header className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b px-4 py-3">
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-sm font-semibold" title={view?.name}>
            {view?.name ?? "문서를 선택해 주세요"}
          </h2>
          <p className="text-muted-foreground text-xs">{view?.id}</p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <ButtonGroup aria-label="캔버스 보기 방식">
            {(["relation", "lineage"] as const).map((value) => (
              <Button
                key={value}
                size="sm"
                variant={mode === value ? "default" : "outline"}
                aria-pressed={mode === value}
                onClick={() => setMode(value)}
              >
                {value === "lineage" ? "Lineage" : "Relation"}
              </Button>
            ))}
          </ButtonGroup>
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label="새로고침"
            disabled={list.isFetching || direct.isFetching}
            onClick={() => {
              void list.refetch();
              if (docId && !listed) void direct.refetch();
            }}
          >
            <RefreshCw className={cn((list.isFetching || direct.isFetching) && "animate-spin")} />
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label={expanded ? "확대 보기 닫기" : "확대 보기"}
            title={expanded ? "확대 보기 닫기" : "확대 보기"}
            onClick={() => void toggleExpanded()}
          >
            {expanded ? <Minimize2 /> : <Maximize2 />}
          </Button>
        </div>
      </header>
      {expandError ? (
        <p role="alert" className="text-destructive px-4 py-2 text-xs">
          이 브라우저에서 확대 보기를 열 수 없습니다.
        </p>
      ) : null}
      <div className="flex min-h-0 flex-1">
        <aside
          aria-label="원천 문서 목록"
          className={cn("w-[280px] shrink-0 overflow-hidden border-r p-3", !listOpen && "hidden")}
        >
          <Explorer
            documents={documents}
            total={list.data?.total ?? null}
            truncated={Boolean(list.data?.documents_truncated)}
            isPending={list.isPending}
            isFetching={list.isFetching}
            error={list.isError ? list.error : null}
            onRetry={() => void list.refetch()}
            search={search}
            onSearch={setSearch}
            searched={q !== ""}
            selectedId={docId ?? documents[0]?.source_id ?? null}
            onSelect={(sourceId) => update({ doc: sourceId, run: null })}
            page={page}
            pageSize={PAGE_SIZE}
            onPage={(next) =>
              update({ page: next > 1 ? String(next) : null, doc: null, run: null })
            }
          />
        </aside>
        <div className="flex min-h-0 min-w-0 flex-1 flex-col">
          <div className="flex shrink-0 items-center gap-3 border-b px-2 py-1">
            <Button
              variant="ghost"
              size="sm"
              className="shrink-0"
              aria-expanded={listOpen}
              onClick={() => setListOpen(!listOpen)}
            >
              {listOpen ? <PanelLeftClose /> : <PanelLeftOpen />}
            </Button>
            {mode === "lineage" && view ? (
              <div className="text-muted-foreground ml-auto flex min-w-0 flex-wrap items-center text-xs">
                <span>처리 순서 · run을 선택하고 내부 작업을 눌러 하위 흐름을 펼치세요.</span>
                {!view.explicit ? <Notice>일부 연결 기록이 없습니다.</Notice> : null}
                {edgesTruncated ? <Notice>일부 처리 흐름만 표시됩니다.</Notice> : null}
              </div>
            ) : null}
          </div>
          <div className={cn("min-h-0 flex-1", mode !== "lineage" && "hidden")}>
            {view ? (
              <ResizablePanelGroup orientation="vertical">
                <ResizablePanel id="lineage-canvas" defaultSize="60%" minSize="35%">
                  <div className="flex h-full min-h-0 flex-col">
                    <div className="bg-muted/20 min-h-0 flex-1">
                      {view.runs.length ? (
                        <LineageCanvas
                          key={view.id}
                          runs={view.runs}
                          selectedRunId={selectedRun?.runId ?? ""}
                          onSelect={selectRun}
                        />
                      ) : (
                        <p className="text-muted-foreground p-6 text-sm">
                          반환된 처리 기록이 없습니다.
                        </p>
                      )}
                    </div>
                  </div>
                </ResizablePanel>
                {selectedRun ? (
                  <>
                    <ResizableHandle withHandle aria-label="그래프와 상세 높이 조절" />
                    <ResizablePanel id="lineage-detail" defaultSize="40%" minSize="20%">
                      <div
                        key={selectedRun.runId}
                        className="h-full overflow-y-auto overscroll-contain p-4 [scrollbar-gutter:stable]"
                      >
                        <RunDetail run={selectedRun} />
                      </div>
                    </ResizablePanel>
                  </>
                ) : null}
              </ResizablePanelGroup>
            ) : direct.isError ? (
              <ErrorRetry
                variant="inline"
                message={direct.error.message}
                onRetry={() => void direct.refetch()}
              />
            ) : list.isPending || direct.isFetching ? (
              <Skeleton className="h-full w-full" />
            ) : (
              <p className="text-muted-foreground p-6 text-sm">
                {direct.data?.document === null
                  ? "이 Job에서 찾을 수 없는 문서입니다."
                  : "목록에서 문서를 선택해 주세요."}
              </p>
            )}
          </div>
          <div
            className={cn(
              "bg-muted/20 flex min-h-0 flex-1 items-center justify-center p-6",
              mode !== "relation" && "hidden",
            )}
          >
            <p className="text-muted-foreground text-center text-sm">
              관계 탐색은 준비 중입니다.
              <br />
              <span className="text-xs">
                관계 데이터가 연결되면 이 영역에서 탐색할 수 있습니다.
              </span>
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}

function Notice({ children }: { children: string }) {
  return (
    <span role="note" className="inline-flex items-center gap-1">
      <Info aria-hidden="true" className="size-3.5 shrink-0" />
      {children}
    </span>
  );
}
