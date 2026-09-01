"use client";

import { Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { ConnectionRow } from "@/lib/api/connections";
import {
  applySpec,
  cancelScan,
  createSpec,
  getScan,
  listFiles,
  setSelected,
  startScan,
} from "@/lib/api/jobs";
import type { SpecFile } from "@/lib/api/jobs.schema";

import { FileSelectTable, PAGE_SIZE } from "./file-select-table";
import {
  canProceed,
  isDuplicateSource,
  isScanning,
  scannedSources,
  type JobSource,
} from "./job-source";
import { SourceAddDialog } from "./source-add-dialog";
import { SourceTable } from "./source-table";

/** Scan 상태 폴링 간격. */
const POLL_MS = 1000;

/**
 * Job 생성 1단계. Source 를 담고 스캔한 뒤 파일을 고른다.
 *
 * @remarks
 * 계약이 Connection 을 하나만 받아 Source 마다 spec 을 만들고 배열로 관리한다.
 */
export function SourceStep() {
  const router = useRouter();
  const { toast } = useToast();
  const [jobName, setJobName] = useState("");
  const [sources, setSources] = useState<JobSource[]>([]);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState(false);

  const [files, setFiles] = useState<SpecFile[]>([]);
  const [total, setTotal] = useState(0);
  const [selectedCount, setSelectedCount] = useState(0);
  const [page, setPage] = useState(0);
  const [query, setQuery] = useState("");
  const [loadingFiles, setLoadingFiles] = useState(false);
  const nextKey = useRef(0);

  const active = sources.find((source) => source.key === activeKey) ?? null;
  const scanning = active?.scan?.state === "running";

  const patch = useCallback((key: string, change: Partial<JobSource>) => {
    setSources((current) =>
      current.map((source) => (source.key === key ? { ...source, ...change } : source)),
    );
  }, []);

  const loadFiles = useCallback(
    async (specId: string, at: number, needle: string) => {
      setLoadingFiles(true);
      try {
        const found = await listFiles({
          spec_id: specId,
          query: needle,
          offset: at * PAGE_SIZE,
          limit: PAGE_SIZE,
        });
        setFiles(found.files);
        setTotal(found.total);
      } catch (cause) {
        toast({
          type: "error",
          title: "파일 목록을 불러오지 못했습니다.",
          description: message(cause),
        });
      } finally {
        setLoadingFiles(false);
      }
    },
    [toast],
  );

  // 스캔 중인 Source 를 폴링한다. 완료 시 그 Source 를 보고 있을 때만 목록을 채운다.
  useEffect(() => {
    const running = sources.filter((source) => source.scan?.state === "running");
    if (running.length === 0) return;

    const timer = setTimeout(() => {
      running.forEach((source) => {
        void getScan(source.scan!.id).then((next) => {
          patch(source.key, { scan: next });
          if (next.state === "done" && source.key === activeKey && source.spec) {
            void loadFiles(source.spec.id, 0, "");
            setSelectedCount(next.summary.files);
          }
        });
      });
    }, POLL_MS);

    return () => clearTimeout(timer);
  }, [sources, activeKey, patch, loadFiles]);

  // 스캔이 도는 동안 페이지를 벗어나면 결과를 잃는다.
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
    const source: JobSource = { key, connection, path, spec: null, scan: null };
    setSources((current) => [...current, source]);
    setActiveKey(key);
    setFiles([]);
    setTotal(0);
    setPage(0);
    setQuery("");

    try {
      const spec = await createSpec({
        name: jobName || "이름 없는 Job",
        connection_id: String(connection.connection_id),
        include_archives: false,
      });
      const scan = await startScan(spec.id);
      patch(key, { spec, scan });
    } catch (cause) {
      toast({ type: "error", title: "Scan 을 시작하지 못했습니다.", description: message(cause) });
      setSources((current) => current.filter((found) => found.key !== key));
      setActiveKey((current) => (current === key ? null : current));
    }
  }

  async function rescan(key: string) {
    const source = sources.find((found) => found.key === key);
    if (!source?.spec) return;
    try {
      patch(key, { scan: await startScan(source.spec.id) });
    } catch (cause) {
      toast({
        type: "error",
        title: "Scan 을 다시 시작하지 못했습니다.",
        description: message(cause),
      });
    }
  }

  function selectSource(key: string) {
    const source = sources.find((found) => found.key === key);
    setActiveKey(key);
    setPage(0);
    setQuery("");
    if (source?.spec) void loadFiles(source.spec.id, 0, "");
  }

  function removeSource(key: string) {
    setSources((current) => current.filter((source) => source.key !== key));
    if (key !== activeKey) return;
    const remaining = sources.filter((source) => source.key !== key);
    const next = scannedSources(remaining)[0] ?? null;
    setActiveKey(next?.key ?? null);
    if (next?.spec) void loadFiles(next.spec.id, 0, "");
    else {
      setFiles([]);
      setTotal(0);
    }
  }

  async function toggle(file: SpecFile, selected: boolean) {
    if (!active?.spec) return;
    setFiles((current) => current.map((row) => (row.id === file.id ? { ...row, selected } : row)));
    setSelectedCount((count) => count + (selected ? 1 : -1));
    await setSelected(active.spec.id, [file.id], selected);
  }

  async function toggleVisible(selected: boolean) {
    if (!active?.spec) return;
    const changed = files.filter((file) => file.selected !== selected);
    setFiles((current) => current.map((row) => ({ ...row, selected })));
    setSelectedCount((count) => count + changed.length * (selected ? 1 : -1));
    await setSelected(
      active.spec.id,
      changed.map((file) => file.id),
      selected,
    );
  }

  /** 스캔이 끝난 Source 를 모두 확정한다. 중간에 실패하면 앞의 것은 확정된 채로 남는다. */
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      for (const source of scannedSources(sources)) await applySpec(source.spec.id);
      toast({ type: "success", title: `Job '${jobName}' 을 만들었습니다.` });
      router.push("/jobs");
    } catch (cause) {
      toast({ type: "error", title: "Job 생성에 실패했습니다.", description: message(cause) });
      setBusy(false);
    }
  }

  const ready = canProceed(sources, jobName, selectedCount);

  return (
    <form onSubmit={(event) => void submit(event)} className="space-y-6">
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
                files={files}
                total={total}
                selectedCount={selectedCount}
                sourceName={active.connection.name}
                page={page}
                query={query}
                scanning={Boolean(scanning)}
                busy={loadingFiles}
                onQuery={(value) => {
                  setQuery(value);
                  setPage(0);
                  if (active.spec) void loadFiles(active.spec.id, 0, value);
                }}
                onPage={(value) => {
                  setPage(value);
                  if (active.spec) void loadFiles(active.spec.id, value, query);
                }}
                onToggle={(file, selected) => void toggle(file, selected)}
                onToggleVisible={(selected) => void toggleVisible(selected)}
                onCancelScan={() => {
                  if (active.scan)
                    void cancelScan(active.scan.id).then((next) =>
                      patch(active.key, { scan: next }),
                    );
                }}
                onRescan={() => void rescan(active.key)}
              />
            </section>
          ) : null}
        </CardContent>
      </Card>

      <SourceAddDialog
        open={adding}
        onOpenChange={setAdding}
        onAdd={(connection, path) => void addSource(connection, path)}
        duplicate={(connectionId, path) => isDuplicateSource(sources, connectionId, path)}
      />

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
          {busy ? "만드는 중…" : "다음"}
        </Button>
      </div>
    </form>
  );
}

function message(cause: unknown) {
  return cause instanceof Error ? cause.message : String(cause);
}
