"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { Panel } from "@ardp/ui";

import { ConnectionPanel } from "@/features/connections/connection-panel";
import type { Connection } from "@/features/connections/schema";
import { formatBytes } from "@/lib/format";

import { FileTable, PAGE_SIZE } from "./file-table";
import {
  applySpec,
  cancelScan,
  createSpec,
  getScan,
  listFiles,
  setSelected,
  startScan,
} from "./load";
import type { Scan, Spec, SpecFile } from "./schema";

//: 스캔 상태를 얼마나 자주 묻는가. 화면의 «파일을 스캔하고 있습니다»가 이 간격으로 갱신된다.
const POLL_MS = 1000;

/**
 * Job 생성 ① Source 설정 — 연결 → 스캔 → 선택 → 확정.
 *
 * ── 스캔을 «접수하고 묻는» 이유 ───────────────────────────────────
 * 원천이 크면 훑기가 오래 걸린다. 한 요청으로 기다리면 프록시 타임아웃에 끊기고,
 * 화면은 실패로 읽는다 — 실제로는 돌고 있는데. 그래서 202 를 받고 상태를 폴링한다.
 * 취소도 그 사이에 들어간다.
 *
 * ── 확정을 «되돌릴 수 없는 것»으로 다루는 이유 ────────────────────
 * 확정한 목록이 수집 대상이 되고, 그 뒤로는 파이프라인이 그것을 읽는다.
 * 확정 전에는 무엇을 고르든 되돌릴 수 있어야 하고, 확정 뒤에는 화면이
 * 「이제 이 목록이다」라고 분명히 말해야 한다.
 */
export function SourceStep() {
  const [connection, setConnection] = useState<Connection | null>(null);
  const [jobName, setJobName] = useState("");
  const [includeArchives, setIncludeArchives] = useState(false);

  const [spec, setSpec] = useState<Spec | null>(null);
  const [scan, setScan] = useState<Scan | null>(null);
  const [files, setFiles] = useState<SpecFile[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(0);
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const refresh = useCallback(
    async (specId: string, at: number, needle: string) => {
      setBusy(true);
      try {
        const found = await listFiles({
          spec_id: specId,
          query: needle,
          offset: at * PAGE_SIZE,
          limit: PAGE_SIZE,
        });
        setFiles(found.files);
        setTotal(found.total);
      } finally {
        setBusy(false);
      }
    },
    [],
  );

  // 스캔이 끝나면 목록을 한 번 당긴다. 끝나기 전에 당기면 «비어 있는 것»을 보여주고,
  // 고객은 그것을 「원천에 파일이 없다」로 읽는다.
  useEffect(() => {
    if (!spec || !scan || scan.state !== "running") return;
    timer.current = setTimeout(async () => {
      const next = await getScan(scan.id);
      setScan(next);
      if (next.state === "done") void refresh(spec.id, 0, "");
    }, POLL_MS);
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [scan, spec, refresh]);

  async function runScan() {
    if (!connection) return;
    setError("");
    try {
      const created =
        spec ??
        (await createSpec({
          name: jobName || "이름 없는 Job",
          connection_id: connection.id,
          include_archives: includeArchives,
        }));
      setSpec(created);
      setScan(await startScan(created.id));
      setFiles([]);
      setTotal(0);
      setPage(0);
      setQuery("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    }
  }

  async function toggle(file: SpecFile, selected: boolean) {
    if (!spec) return;
    setFiles((current) =>
      current.map((row) => (row.id === file.id ? { ...row, selected } : row)),
    );
    await setSelected(spec.id, [file.id], selected);
  }

  async function toggleVisible(selected: boolean) {
    if (!spec) return;
    const ids = files.map((file) => file.id);
    setFiles((current) => current.map((row) => ({ ...row, selected })));
    await setSelected(spec.id, ids, selected);
  }

  async function confirm() {
    if (!spec) return;
    setError("");
    try {
      setSpec(await applySpec(spec.id));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    }
  }

  const scanning = scan?.state === "running";
  const applied = spec?.state === "applied";

  return (
    <>
      <Panel title="Job 이름">
        <input
          value={jobName}
          onChange={(event) => setJobName(event.target.value)}
          placeholder="예: 고객 상담 데이터 분석"
          disabled={applied}
        />
      </Panel>

      <ConnectionPanel picked={connection?.id} onPick={setConnection} />

      <Panel title="수집 옵션">
        <label>
          <input
            type="checkbox"
            checked={includeArchives}
            onChange={(event) => setIncludeArchives(event.target.checked)}
            disabled={Boolean(spec)}
          />
          압축 파일 포함
        </label>
        {spec ? (
          <small> 정의가 만들어진 뒤에는 바꿀 수 없다 — 새 Job 으로 만든다.</small>
        ) : null}
      </Panel>

      <Panel title="File 선택">
        {!connection ? (
          <p className="empty">먼저 Connection 을 고른다.</p>
        ) : (
          <>
            <div>
              <button type="button" onClick={() => void runScan()} disabled={scanning || applied}>
                {scan ? "Scan 재실행" : "Scan"}
              </button>
              {scanning ? (
                <>
                  <span>파일을 스캔하고 있습니다.</span>
                  <button
                    type="button"
                    onClick={async () => setScan(await cancelScan(scan.id))}
                  >
                    취소
                  </button>
                </>
              ) : null}
              {scan?.state === "done" ? (
                <span>
                  {scan.summary.files}개 파일 ({formatBytes(scan.summary.total_bytes)})
                </span>
              ) : null}
              {scan?.state === "failed" ? <span role="alert">스캔 실패: {scan.error}</span> : null}
            </div>

            {/* 비어 있는 것과 못 읽는 것은 다르다 — 삼키면 권한 문제가 «폴더가 비었네»로 보인다 */}
            {scan?.summary.unreadable.length ? (
              <p role="status">
                읽지 못한 항목 {scan.summary.unreadable.length}건 — {scan.summary.unreadable[0]}
              </p>
            ) : null}

            {spec ? (
              <FileTable
                files={files}
                total={total}
                page={page}
                query={query}
                busy={busy}
                onQuery={(value) => {
                  setQuery(value);
                  setPage(0);
                  void refresh(spec.id, 0, value);
                }}
                onPage={(value) => {
                  setPage(value);
                  void refresh(spec.id, value, query);
                }}
                onToggle={(file, selected) => void toggle(file, selected)}
                onToggleVisible={(selected) => void toggleVisible(selected)}
              />
            ) : null}
          </>
        )}
      </Panel>

      {error ? <p role="alert">{error}</p> : null}

      <div>
        {applied ? (
          <p role="status">확정됨 — 이 목록이 수집 대상이다.</p>
        ) : (
          <button type="button" onClick={() => void confirm()} disabled={!spec || scanning}>
            선택 확정
          </button>
        )}
      </div>
    </>
  );
}
