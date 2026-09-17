"use client";

import { useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { Pagination } from "@/components/ardp/pagination";
import { StatusBadge } from "@/components/ardp/status-badge";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { TableCell, TableHead } from "@/components/ui/table";
import { DEFAULT_PAGE_SIZE } from "@/lib/pagination";

import { STAGE_LABEL } from "../../../_components/job-ui";
import { CopyCell, detailGrid, DetailRow } from "./detail-row";
import { panel } from "./panel";
import { registration, type ProcessingStage, type Scenario } from "./processing-data";

/** 화면에 세워 둘 산출물 이름. 실제 API 를 보게 되면 사라진다. */
const NAMES = [
  "서비스 이용 가이드.pdf",
  "제품 매뉴얼.pdf",
  "고객 지원 FAQ.csv",
  "계정 관리.pdf",
  "결제 및 환불 정책.pdf",
  "관리자 설정.pdf",
];

/** 경로에 끼울 run id. 실제 API 를 보게 되면 사라진다. */
const RUN_IDS = [
  "8aea097a-85e2-5263-b981-3ec98f6959ba",
  "1c40b2de-0f71-4a83-9d15-7b2e6c8a4419",
  "4f81e6c3-92ab-4d70-8e15-2c9f7a1b6d38",
  "b73d5e91-0c48-4a26-9f83-5d1e8c4b7a02",
  "2e9a4c87-6b13-4f52-a8d9-3c7e1f6b9084",
  "9d2f7b05-3e64-48c1-b7a2-6f8c5d4e1930",
];

/** {@link OutputBrowser} 의 props. */
export interface OutputBrowserProps {
  stages: ProcessingStage[];
  scenario: Scenario;
}

/** 단계 하나가 만들어 낸 산출물 목록. */
export function OutputBrowser({ stages, scenario }: OutputBrowserProps) {
  const [outputStep, setOutputStep] = useState("ingest");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const [detail, setDetail] = useState<{
    name: string;
    failed: boolean;
    uri: string | null;
  } | null>(null);

  const output = stages.find((item) => item.id === outputStep)!;
  const outputs =
    output.total === null
      ? []
      : NAMES.map((name, index) => {
          const failed = index === 5 && output.failed > 0;
          return {
            name,
            source: registration.sources[index % 3].name,
            failed,
            // 실패하면 산출물이 없어 경로도 없다 — 계약의 `output_uri` 가 null 인 경우.
            uri: failed ? null : `s3://ardp/job/81/${outputStep}/${RUN_IDS[index]}/${name}`,
          };
        });
  const filtered = outputs.filter(
    (item) =>
      item.name.toLowerCase().includes(search.toLowerCase()) &&
      (status === "all" || (status === "failed" ? item.failed : !item.failed)),
  );
  const inactive = scenario === "FAILED" || scenario === "CANCELED";

  return (
    <>
      <section className={panel} aria-label="단계 별 산출물">
        {/* 건수는 Pagination 이 좌측에 낸다 — 제목 옆에 또 두면 두 곳이 갈린다. */}
        <h2 className="mb-3 text-sm font-semibold">단계 별 산출물</h2>
        <div className="mb-3 flex flex-wrap gap-2">
          <select
            aria-label="산출물 단계 필터"
            className="bg-background h-8 rounded-md border px-2 text-xs"
            value={outputStep}
            onChange={(event) => {
              setOutputStep(event.target.value);
              setStatus("all");
              setPage(1);
            }}
          >
            {stages.map((stage) => (
              <option key={stage.id} value={stage.id}>
                {STAGE_LABEL[stage.id]}
              </option>
            ))}
          </select>
          <select
            aria-label="산출물 상태 필터"
            className="bg-background h-8 rounded-md border px-2 text-xs"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(1);
            }}
          >
            <option value="all">모든 상태</option>
            <option value="success">완료</option>
            <option value="failed">실패</option>
          </select>
          <Input
            className="h-8 min-w-40 flex-1 text-xs"
            aria-label="산출물 이름 검색"
            placeholder="산출물 이름 검색"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
          />
        </div>
        <DataTable
          rows={filtered.slice((page - 1) * pageSize, page * pageSize)}
          rowKey={(item) => item.name}
          columnCount={5}
          className="[&_table]:min-w-[760px] [&_table]:text-xs"
          empty={
            output.total === null
              ? inactive
                ? "미수행 · 산출물 없음"
                : "실행 대기 · 산출물 없음"
              : "검색 결과 없음"
          }
          head={
            <>
              {["산출물 이름", "Source 이름", "저장 경로", "상태", "상세"].map((label) => (
                <TableHead key={label} scope="col">
                  {label}
                </TableHead>
              ))}
            </>
          }
          renderRow={(item) => (
            <>
              <TableCell className="font-medium">{item.name}</TableCell>
              <TableCell className="text-muted-foreground">{item.source}</TableCell>
              {item.uri === null ? (
                <TableCell className="text-muted-foreground">—</TableCell>
              ) : (
                <CopyCell label="저장 경로" value={item.uri} />
              )}
              <TableCell>
                <StatusBadge tone={item.failed ? "error" : "success"}>
                  {item.failed ? "실패" : "완료"}
                </StatusBadge>
              </TableCell>
              <TableCell>
                <button
                  className="text-primary rounded hover:underline focus-visible:outline-2"
                  type="button"
                  aria-label={`${item.name} 상세 보기`}
                  onClick={() => setDetail(item)}
                >
                  보기
                </button>
              </TableCell>
            </>
          )}
        />
        <Pagination
          page={page}
          pageSize={pageSize}
          total={filtered.length}
          unit="건"
          onPage={setPage}
          onPageSize={setPageSize}
          className="mt-3"
        />
      </section>
      <Dialog
        open={detail !== null}
        onOpenChange={(open) => {
          if (!open) setDetail(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{detail?.name}</DialogTitle>
            <DialogDescription>{STAGE_LABEL[outputStep]}</DialogDescription>
          </DialogHeader>
          <p className="text-sm">
            {detail?.failed ? "산출물 생성 실패 · 요청 시간 초과" : "산출물 생성 완료"}
          </p>
          {detail?.uri ? (
            <dl className={detailGrid}>
              <DetailRow label="저장 경로" value={detail.uri} copyable />
            </dl>
          ) : null}
        </DialogContent>
      </Dialog>
    </>
  );
}
