"use client";

import { Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useFormSubmit } from "@/hooks/use-form-submit";
import type { ConnectionRow } from "@/lib/api/connections";
import {
  cancelScan,
  listScanItems,
  listScans,
  rerunScan,
  startScan,
  updateSelection,
  type Scan,
  type ScanItem,
} from "@/lib/api/scans";

import { FileSelectTable, PAGE_SIZE } from "./file-select-table";
import {
  canProceed,
  isDuplicateSource,
  isScanning,
  isSettled,
  scannedSources,
  sourceState,
  type JobSource,
} from "./job-source";
import { SourceAddDialog } from "./source-add-dialog";
import { SourceTable } from "./source-table";

/** Scan 상태 폴링 간격. */
const POLL_MS = 5000;

/** 검색어 입력 정지 후 질의 전송까지의 대기 시간. */
const TYPING_PAUSE_MS = 500;

/** Job 생성 1단계. Source 추가·스캔·항목 선택. */
export function SourceStep() {
  const router = useRouter();
  const { toast } = useToast();
  const [jobName, setJobName] = useState("");
  const [sources, setSources] = useState<JobSource[]>([]);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  const [items, setItems] = useState<ScanItem[]>([]);
  const [total, setTotal] = useState(0);
  const [selectedCount, setSelectedCount] = useState(0);
  const [page, setPage] = useState(1);
  /** 입력창 표시값. 매 입력마다 갱신. */
  const [query, setQuery] = useState("");
  /** 질의 전송값. 입력 정지 후 반영. */
  const [settled, setSettled] = useState("");
  const [loadingItems, setLoadingItems] = useState(false);
  const nextKey = useRef(0);

  const { submitting: busy, handleSubmit } = useFormSubmit(
    async () => {
      if (!canProceed(sources, jobName, selectedCount)) return;
      // Job 등록 API 미구현. 스캔과 선택은 서버에 보관된 상태.
      toast({
        type: "info",
        title: "다음 단계는 준비 중입니다.",
        description: `'${jobName}' 의 선택 ${selectedCount}건은 저장되어 있습니다.`,
      });
    },
    {
      onError: (detail) =>
        toast({ type: "error", title: "Job 생성에 실패했습니다.", description: detail }),
    },
  );

  const active = sources.find((source) => source.key === activeKey) ?? null;
  const scanning = active ? sourceState(active) === "scanning" : false;

  // 의존성 포함 시 폴링의 scan 갱신마다 effect 재실행.
  const activeKeyRef = useRef(activeKey);
  activeKeyRef.current = activeKey;
  const activeScanIdRef = useRef<number | undefined>(undefined);
  activeScanIdRef.current = active?.scan?.scan_id;
  const settledRef = useRef(settled);
  settledRef.current = settled;

  const patch = useCallback((key: string, change: Partial<JobSource>) => {
    setSources((current) =>
      current.map((source) => (source.key === key ? { ...source, ...change } : source)),
    );
  }, []);

  const loadItems = useCallback(async (scanId: number, at: number, needle: string) => {
    setLoadingItems(true);
    try {
      const found = await listScanItems(scanId, { q: needle, page: at, size: PAGE_SIZE });
      setItems(found.items);
      setTotal(found.total);
      setSelectedCount(found.selected_count);
    } finally {
      setLoadingItems(false);
    }
  }, []);

  // 진행 중인 스캔을 일괄 조회.
  useEffect(() => {
    const running = sources.filter(
      (source): source is JobSource & { scan: Scan } => source.scan !== null && !isSettled(source),
    );
    if (running.length === 0) return;

    const timer = setTimeout(() => {
      void listScans(running.map((source) => source.scan.scan_id)).then((fresh) => {
        const byId = new Map(fresh.map((scan) => [scan.scan_id, scan]));

        setSources((current) =>
          current.map((source) => {
            const next = source.scan ? byId.get(source.scan.scan_id) : undefined;
            return next ? { ...source, scan: next } : source;
          }),
        );

        // 표시 중인 Source 완료 시 목록 조회. 검색 중이면 해당 조건 유지.
        const active = running.find((source) => source.key === activeKeyRef.current);
        const next = active ? byId.get(active.scan.scan_id) : undefined;
        if (next && isSettled({ ...active!, scan: next })) {
          void loadItems(next.scan_id, 1, settledRef.current);
        }
      });
    }, POLL_MS);

    return () => clearTimeout(timer);
  }, [sources, loadItems]);

  // 입력마다 호출 시 요청 누적.
  useEffect(() => {
    const timer = setTimeout(() => setSettled(query), TYPING_PAUSE_MS);
    return () => clearTimeout(timer);
  }, [query]);

  // 행 이동 시에는 selectSource 가 별도 조회.
  useEffect(() => {
    const scanId = activeScanIdRef.current;
    if (scanId === undefined) return;
    setPage(1);
    void loadItems(scanId, 1, settled);
  }, [settled, loadItems]);

  // 스캔 중 페이지 이탈 시 결과 유실.
  useEffect(() => {
    if (!isScanning(sources) && !busy) return;
    function warn(event: BeforeUnloadEvent) {
      event.preventDefault();
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [sources, busy]);

  async function addSource(connection: ConnectionRow, path: string) {
    const key = `source-${++nextKey.current}`;
    setSources((current) => [...current, { key, connection, path, scan: null }]);
    setActiveKey(key);
    setItems([]);
    setTotal(0);
    setSelectedCount(0);
    setPage(1);
    setQuery("");
    setSettled("");

    try {
      const scan = await startScan({
        connection_id: connection.connection_id,
        source_path: path || null,
      });
      patch(key, { scan });
    } catch (cause) {
      toast({ type: "error", title: "Scan 을 시작하지 못했습니다.", description: message(cause) });
      setSources((current) => current.filter((found) => found.key !== key));
      setActiveKey((current) => (current === key ? null : current));
    }
  }

  async function rescan(key: string) {
    const scanId = sources.find((found) => found.key === key)?.scan?.scan_id;
    if (scanId === undefined) return;
    try {
      patch(key, { scan: await rerunScan(scanId) });
    } catch (cause) {
      toast({
        type: "error",
        title: "Scan 을 다시 시작하지 못했습니다.",
        description: message(cause),
      });
    }
  }

  function selectSource(key: string) {
    const scanId = sources.find((found) => found.key === key)?.scan?.scan_id;
    setActiveKey(key);
    setPage(1);
    setQuery("");
    setSettled("");
    if (scanId !== undefined) void loadItems(scanId, 1, "");
  }

  function removeSource(key: string) {
    const remaining = sources.filter((source) => source.key !== key);
    setSources(remaining);
    if (key !== activeKey) return;

    const next = scannedSources(remaining)[0] ?? null;
    setActiveKey(next?.key ?? null);
    setPage(1);
    setQuery("");
    setSettled("");
    if (next) {
      void loadItems(next.scan.scan_id, 1, "");
    } else {
      setItems([]);
      setTotal(0);
      setSelectedCount(0);
    }
  }

  /** 항목 하나의 선택 변경. */
  async function toggle(item: ScanItem, selected: boolean) {
    const scanId = active?.scan?.scan_id;
    if (scanId === undefined) return;

    setItems((current) =>
      current.map((row) =>
        row.item_id === item.item_id ? { ...row, is_selected: selected } : row,
      ),
    );
    try {
      const result = await updateSelection(scanId, {
        item_ids: [item.item_id],
        is_selected: selected,
        all: false,
        include_archives: false,
        // item_ids 지정 시 미사용. 계약상 필수.
        q: "",
      });
      setSelectedCount(result.selected_count);
    } catch (cause) {
      toast({ type: "error", title: "선택을 바꾸지 못했습니다.", description: message(cause) });
      void loadItems(scanId, page, settled);
    }
  }

  /** 현재 검색 조건에 해당하는 항목 전체의 선택 변경. */
  async function toggleVisible(selected: boolean) {
    const scanId = active?.scan?.scan_id;
    if (scanId === undefined) return;

    setItems((current) => current.map((row) => ({ ...row, is_selected: selected })));
    try {
      const result = await updateSelection(scanId, {
        is_selected: selected,
        all: true,
        q: settled,
        include_archives: false,
      });
      setSelectedCount(result.selected_count);
    } catch (cause) {
      toast({ type: "error", title: "선택을 바꾸지 못했습니다.", description: message(cause) });
      void loadItems(scanId, page, settled);
    }
  }

  const ready = canProceed(sources, jobName, selectedCount);

  return (
    <>
      <form onSubmit={handleSubmit} className="space-y-6">
        <Card>
          <CardContent className="divide-y p-0">
            <div className="flex flex-col gap-2 p-6 sm:flex-row sm:items-center sm:gap-6">
              <Label htmlFor="job-name" className="sm:w-32 sm:shrink-0">
                <span className="text-status-error">*</span> Job 이름
              </Label>
              <Input
                id="job-name"
                value={jobName}
                disabled={busy}
                onChange={(event) => setJobName(event.target.value)}
                placeholder="예: 고객 상담 데이터 분석"
              />
            </div>

            <section className="space-y-4 p-6">
              <header className="flex items-center justify-between gap-3">
                <h2 className="text-sm font-semibold">
                  <span className="text-status-error">*</span> Source 설정
                </h2>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={busy}
                  onClick={() => setAdding(true)}
                >
                  <Plus className="size-4" />
                  추가
                </Button>
              </header>

              <SourceTable
                sources={sources}
                activeKey={activeKey}
                onSelect={selectSource}
                onRemove={removeSource}
                onRescan={(key) => void rescan(key)}
              />
            </section>

            {active ? (
              <section className="p-6">
                <FileSelectTable
                  items={items}
                  total={total}
                  selectedCount={selectedCount}
                  sourceName={active.connection.name}
                  page={page}
                  query={query}
                  scanning={scanning}
                  // 입력 반영 전에도 대기 상태 표시.
                  busy={loadingItems || query !== settled}
                  onQuery={setQuery}
                  onPage={(value) => {
                    setPage(value);
                    if (active.scan) void loadItems(active.scan.scan_id, value, settled);
                  }}
                  onToggle={(item, selected) => void toggle(item, selected)}
                  onToggleVisible={(selected) => void toggleVisible(selected)}
                  onCancelScan={() => {
                    if (active.scan) {
                      void cancelScan(active.scan.scan_id).then((next) =>
                        patch(active.key, { scan: next }),
                      );
                    }
                  }}
                  onRescan={() => void rescan(active.key)}
                />
              </section>
            ) : null}
          </CardContent>
        </Card>

        <div className="flex items-center justify-end gap-3">
          {isScanning(sources) ? (
            <p className="text-muted-foreground mr-auto text-sm">
              스캔이 끝나야 다음 단계로 넘어갈 수 있습니다.
            </p>
          ) : null}
          <Button
            type="button"
            variant="outline"
            disabled={busy}
            onClick={() => router.push("/jobs")}
          >
            취소
          </Button>
          <Button type="submit" disabled={!ready || busy}>
            다음
          </Button>
        </div>
      </form>

      {/* form 밖에 둔다. 안에 있으면 대화상자의 submit 이 바깥 form 까지 전파. */}
      <SourceAddDialog
        open={adding}
        onOpenChange={setAdding}
        onAdd={(connection, path) => void addSource(connection, path)}
        duplicate={(connectionId, path) => isDuplicateSource(sources, connectionId, path)}
      />
    </>
  );
}

/** 예외에서 토스트 표시용 문구 추출. */
function message(cause: unknown) {
  return cause instanceof Error ? cause.message : String(cause);
}
