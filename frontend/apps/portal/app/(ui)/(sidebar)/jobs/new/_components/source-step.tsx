"use client";

import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { blockImplicitSubmit, useFormSubmit, messageOf } from "@/hooks/use-form-submit";
import { useLeaveConfirm } from "@/hooks/use-leave-guard";
import type { ConnectionRow } from "@/lib/api/connections";
import { getScanSelectedCount, type Scan, type ScanItem } from "@/lib/api/scans";
import {
  scanItemsQueryOptions,
  scansQueryOptions,
  useCancelScan,
  useRerunScan,
  useStartScan,
  useUpdateSelection,
} from "@/lib/queries/scans";

import { ConnectionAddDialog } from "./connection-add-dialog";
import { FileSelectTable, PAGE_SIZE } from "./file-select-table";
import {
  canProceed,
  isDuplicateSource,
  isScanning,
  sourceState,
  type JobSource,
} from "./job-source";
import type { JobSourceSelection } from "./job-source-selection";
import { SourceTable } from "./source-table";

/** 검색어 입력 정지 후 질의 전송까지의 대기 시간. */
const TYPING_PAUSE_MS = 500;

/** Job 생성 1단계. Source 추가·스캔·항목 선택. */
export function SourceStep({
  onNext,
  onDirty,
}: {
  onNext?: (selection: JobSourceSelection) => void;
  /** 지킬 내용의 유무 보고. 위저드가 이탈 확인에 사용 */
  onDirty?: (dirty: boolean) => void;
}) {
  const router = useRouter();
  const askLeave = useLeaveConfirm({
    description: "입력한 Job 정보와 선택한 파일이 저장되지 않습니다.",
  });
  const { toast } = useToast();
  const [jobName, setJobName] = useState("");
  const [sources, setSources] = useState<JobSource[]>([]);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [page, setPage] = useState(1);
  /** 입력창 표시값. 매 입력마다 갱신. */
  const [query, setQuery] = useState("");
  /** 질의 전송값. 입력 정지 후 반영. */
  const [settled, setSettled] = useState("");
  const nextKey = useRef(0);

  const scanIds = sources.flatMap((source) => source.scanId ?? []);
  const { data: scans } = useQuery(scansQueryOptions(scanIds));

  const scanOf = (source: JobSource): Scan | undefined =>
    scans?.find((scan) => scan.scan_id === source.scanId);

  const active = sources.find((source) => source.key === activeKey) ?? null;
  const activeScan = active ? scanOf(active) : undefined;
  const activeState = sourceState(activeScan);
  const scanning = activeState === "scanning";
  // 진행 중 조회의 빈 결과가 캐시되지 않게 하고, done 전환 시 쿼리를 처음 활성화한다.
  const itemScanId = activeState === "done" ? active?.scanId : undefined;

  const itemsQuery = useQuery(
    scanItemsQueryOptions(itemScanId, { q: settled, page, size: PAGE_SIZE }),
  );
  const items = itemsQuery.data?.items ?? [];
  const total = itemsQuery.data?.total ?? 0;
  const selectedCount = itemsQuery.data?.selected_count ?? 0;

  const startScan = useStartScan();
  const cancelScan = useCancelScan();
  const rerunScan = useRerunScan();
  const updateSelection = useUpdateSelection(active?.scanId);

  const states = sources.map((source) => sourceState(scanOf(source)));

  const { submitting: busy, handleSubmit } = useFormSubmit(
    async () => {
      if (!canProceed(states, jobName, selectedCount)) return;
      if (onNext) {
        const summaries = await Promise.all(
          sources.flatMap((source) => {
            const scanId = source.scanId;
            if (scanId === undefined || sourceState(scanOf(source)) !== "done") return [];
            return [
              getScanSelectedCount(scanId).then((count) => ({
                scanId,
                connectionId: source.connection.connection_id,
                name: source.connection.name,
                connectionType: source.connection.connection_type,
                config: source.connection.config,
                selectedCount: count,
              })),
            ];
          }),
        );
        if (!summaries.some((source) => source.selectedCount > 0))
          throw new Error("파일을 한 개 이상 선택해 주세요.");
        onNext({
          jobName: jobName.trim(),
          scanIds: summaries.map((source) => source.scanId),
          sources: summaries,
        });
        return;
      }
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

  // 입력마다 호출 시 요청 누적.
  useEffect(() => {
    const timer = setTimeout(() => setSettled(query), TYPING_PAUSE_MS);
    return () => clearTimeout(timer);
  }, [query]);

  // 스캔 결과와 선택은 이탈하면 잃는다. 확인 창은 위저드가 띄운다.
  const dirty = jobName.trim() !== "" || sources.length > 0;
  useEffect(() => onDirty?.(dirty), [dirty, onDirty]);

  /** 표시 중인 Source 와 조회 조건 초기화. */
  function focus(key: string | null) {
    setActiveKey(key);
    setPage(1);
    setQuery("");
    setSettled("");
  }

  async function addSource(connection: ConnectionRow) {
    const key = `source-${++nextKey.current}`;
    setSources((current) => [...current, { key, connection }]);
    focus(key);

    try {
      // 수집 범위는 Connection 이 보유. 화면에서 경로를 덧붙이지 않는다.
      const scan = await startScan.mutateAsync({
        connection_id: connection.connection_id,
        source_path: null,
      });
      setSources((current) =>
        current.map((source) =>
          source.key === key ? { ...source, scanId: scan.scan_id } : source,
        ),
      );
    } catch (cause) {
      toast({
        type: "error",
        title: "Scan 을 시작하지 못했습니다.",
        description: messageOf(cause),
      });
      setSources((current) => current.filter((found) => found.key !== key));
      setActiveKey((current) => (current === key ? null : current));
    }
  }

  /**
   * 스캔 취소. 이미 종료된 스캔은 결과를 즉시 조회.
   *
   * @remarks
   * 스캔이 짧으면 버튼을 누른 시점에 이미 완료. 취소 성공 여부와 무관하게 상태와
   * 항목을 무효화하므로 다음 렌더에 결과 반영.
   */
  async function stopScan(key: string) {
    const scanId = sources.find((found) => found.key === key)?.scanId;
    if (scanId === undefined) return;

    try {
      await cancelScan.mutateAsync(scanId);
    } catch (cause) {
      toast({ type: "error", title: "Scan 을 멈추지 못했습니다.", description: messageOf(cause) });
    }
  }

  /** 재스캔. 새 `scan_id` 를 받아 Source 에 반영. */
  async function rescan(key: string) {
    const scanId = sources.find((found) => found.key === key)?.scanId;
    if (scanId === undefined) return;

    try {
      const fresh = await rerunScan.mutateAsync(scanId);
      setSources((current) =>
        current.map((source) =>
          source.key === key ? { ...source, scanId: fresh.scan_id } : source,
        ),
      );
    } catch (cause) {
      toast({
        type: "error",
        title: "Scan 을 다시 시작하지 못했습니다.",
        description: messageOf(cause),
      });
    }
  }

  function removeSource(key: string) {
    const remaining = sources.filter((source) => source.key !== key);
    setSources(remaining);
    if (key !== activeKey) return;

    const next = remaining.find((source) => sourceState(scanOf(source)) === "done") ?? null;
    focus(next?.key ?? null);
  }

  /** 선택 변경. 실패 시 서버 값으로 복구. */
  async function changeSelection(input: Parameters<typeof updateSelection.mutateAsync>[0]) {
    if (active?.scanId === undefined) return;
    try {
      await updateSelection.mutateAsync(input);
    } catch (cause) {
      toast({ type: "error", title: "선택을 바꾸지 못했습니다.", description: messageOf(cause) });
    }
  }

  /** 항목 하나의 선택 변경. */
  function toggle(item: ScanItem, selected: boolean) {
    void changeSelection({
      item_ids: [item.item_id],
      is_selected: selected,
      all: false,
      include_archives: false,
      // item_ids 지정 시 미사용. 계약상 필수.
      q: "",
    });
  }

  /** 현재 검색 조건에 해당하는 항목 전체의 선택 변경. */
  function toggleVisible(selected: boolean) {
    void changeSelection({
      is_selected: selected,
      all: true,
      q: settled,
      include_archives: false,
    });
  }

  const ready = canProceed(states, jobName, selectedCount);

  return (
    <>
      <form onSubmit={handleSubmit} onKeyDown={blockImplicitSubmit}>
        <fieldset disabled={busy || updateSelection.isPending} className="space-y-6">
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
                  scanOf={scanOf}
                  activeKey={activeKey}
                  onSelect={focus}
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
                    busy={itemsQuery.isFetching || query !== settled}
                    onQuery={setQuery}
                    onPage={setPage}
                    onToggle={toggle}
                    onToggleVisible={toggleVisible}
                    onCancelScan={() => void stopScan(active.key)}
                    onRescan={() => void rescan(active.key)}
                  />
                </section>
              ) : null}
            </CardContent>
          </Card>

          <div className="flex items-center justify-end gap-3">
            {isScanning(states) ? (
              <p className="text-muted-foreground mr-auto text-sm">
                스캔이 끝나야 다음 단계로 넘어갈 수 있습니다.
              </p>
            ) : null}
            <Button
              type="button"
              variant="outline"
              disabled={busy}
              onClick={() => void askLeave(dirty).then((leave) => leave && router.push("/jobs"))}
            >
              취소
            </Button>
            <Button type="submit" disabled={!ready || busy}>
              다음
            </Button>
          </div>
        </fieldset>
      </form>

      {/* form 밖에 둔다. 안에 있으면 대화상자의 submit 이 바깥 form 까지 전파. */}
      <ConnectionAddDialog
        direction="source"
        open={adding}
        onOpenChange={setAdding}
        onAdd={(connection) => void addSource(connection)}
        duplicate={(connectionId) => isDuplicateSource(sources, connectionId)}
        title="Source 추가"
        description="수집할 원천 Connection 을 선택해 주세요."
      />
    </>
  );
}
