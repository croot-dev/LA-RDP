"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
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
import type { Scan, Spec, SpecFile } from "@/lib/api/jobs.schema";
import { formatBytes } from "@/lib/format";

import { ConnectionPanel } from "./connection-panel";
import { FileTable, PAGE_SIZE } from "./file-table";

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
  const [connection, setConnection] = useState<ConnectionRow | null>(null);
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

  const refresh = useCallback(async (specId: string, at: number, needle: string) => {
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
  }, []);

  // 스캔이 끝나면 목록을 한 번 당긴다. 끝나기 전에 당기면 «비어 있는 것»을 보여주고,
  // 고객은 그것을 「원천에 파일이 없다」로 읽는다.
  useEffect(() => {
    if (!spec || !scan || scan.state !== "running") return;
    timer.current = setTimeout(() => {
      void getScan(scan.id).then((next) => {
        setScan(next);
        if (next.state === "done") void refresh(spec.id, 0, "");
      });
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
          connection_id: connection.connection_id,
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
    setFiles((current) => current.map((row) => (row.id === file.id ? { ...row, selected } : row)));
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
      <Card>
        <CardHeader>
          <CardTitle>Job 이름</CardTitle>
        </CardHeader>
        <CardContent>
          <Input
            className="max-w-md"
            value={jobName}
            onChange={(event) => setJobName(event.target.value)}
            placeholder="예: 고객 상담 데이터 분석"
            disabled={applied}
          />
        </CardContent>
      </Card>

      <ConnectionPanel picked={connection?.connection_id} onPick={setConnection} />

      <Card>
        <CardHeader>
          <CardTitle>수집 옵션</CardTitle>
        </CardHeader>
        <CardContent>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={includeArchives}
              onChange={(event) => setIncludeArchives(event.target.checked)}
              disabled={Boolean(spec)}
            />
            압축 파일 포함
          </label>
          {spec ? (
            <p className="text-muted-foreground mt-1.5 text-xs">
              정의가 만들어진 뒤에는 바꿀 수 없다 — 새 Job 으로 만든다.
            </p>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>File 선택</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {!connection ? (
            <p className="text-muted-foreground text-sm">먼저 Connection 을 고른다.</p>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-3">
                <Button type="button" onClick={() => void runScan()} disabled={scanning || applied}>
                  {scan ? "Scan 재실행" : "Scan"}
                </Button>
                {scanning ? (
                  <>
                    <StatusBadge tone="running">파일을 스캔하고 있습니다</StatusBadge>
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => void cancelScan(scan.id).then(setScan)}
                    >
                      취소
                    </Button>
                  </>
                ) : null}
                {scan?.state === "done" ? (
                  <span className="text-muted-foreground text-sm">
                    {scan.summary.files}개 파일 ({formatBytes(scan.summary.total_bytes)})
                  </span>
                ) : null}
                {scan?.state === "failed" ? (
                  <span role="alert" className="text-status-error text-sm">
                    스캔 실패: {scan.error}
                  </span>
                ) : null}
              </div>

              {/* 비어 있는 것과 못 읽는 것은 다르다 — 삼키면 권한 문제가 «폴더가 비었네»로 보인다 */}
              {scan?.summary.unreadable.length ? (
                <p role="status" className="text-status-review text-sm">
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
        </CardContent>
      </Card>

      {error ? (
        <p role="alert" className="text-status-error text-sm">
          {error}
        </p>
      ) : null}

      <div>
        {applied ? (
          <StatusBadge tone="success">확정됨 — 이 목록이 수집 대상이다</StatusBadge>
        ) : (
          <Button type="button" onClick={() => void confirm()} disabled={!spec || scanning}>
            선택 확정
          </Button>
        )}
      </div>
    </>
  );
}
