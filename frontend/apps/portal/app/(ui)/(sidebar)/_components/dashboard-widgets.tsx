"use client";

import { Activity, AlertTriangle, CheckCircle2, Clock3, Workflow } from "lucide-react";

import { DataTable } from "@/components/ardp/data-table";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { TableCell, TableHead } from "@/components/ui/table";

import { PipelineThroughputChart } from "./dashboard-charts";

const SUMMARY_ITEMS = [
  { label: "실행 중", value: "3건", detail: "스캔 중 1건", icon: Workflow },
  { label: "실패", value: "1건", detail: "실패율 5.9%", icon: AlertTriangle },
  { label: "완료율", value: "94.1%", detail: "전일 대비 +2.4%", icon: CheckCircle2 },
  { label: "현재 병목", value: "의미분석", detail: "35건 대기", icon: Activity },
] as const;

const PIPELINE_STAGES = [
  { name: "수집", status: "완료", progress: 100, waiting: 2 },
  { name: "추출", status: "완료", progress: 100, waiting: 4 },
  { name: "의미분석", status: "실행", progress: 64, waiting: 35 },
  { name: "관계분석", status: "실패", progress: 28, waiting: 12 },
  { name: "패키징", status: "대기", progress: 8, waiting: 8 },
] as const;

const ACTION_ITEMS = [
  {
    type: "Job",
    target: "daily-customer-profile",
    issue: "관계분석 단계 실행 실패",
    status: "실패",
    time: "09:18",
  },
  {
    type: "Governance",
    target: "customer-contact-policy",
    issue: "정책 예외 승인 필요",
    status: "검토 대기",
    time: "07:16",
  },
  {
    type: "Component",
    target: "ardp-semantic",
    issue: "평균 응답 시간 2.8초",
    status: "응답 지연",
    time: "09:24",
  },
] as const;

function PipelineStatusBadge({ status }: { status: (typeof PIPELINE_STAGES)[number]["status"] }) {
  const tone =
    status === "완료"
      ? "success"
      : status === "실패"
        ? "error"
        : status === "실행"
          ? "running"
          : "waiting";
  return <StatusBadge tone={tone}>{status}</StatusBadge>;
}

export function DashboardWidgets() {
  return (
    <div className="space-y-6">
      <section aria-labelledby="operations-summary-title">
        <Card className="py-0">
          {/* <CardHeader className="border-b py-4">
            <div className="flex items-center justify-between gap-3">
              <div>
                <CardTitle id="operations-summary-title" className="text-base">
                  운영 요약
                </CardTitle>
                <CardDescription>현재 Pipeline에서 우선 확인할 핵심 상태입니다.</CardDescription>
              </div>
              <Badge variant="outline">실시간</Badge>
            </div>
          </CardHeader> */}
          <CardContent className="grid p-0 sm:grid-cols-2 xl:grid-cols-4">
            {SUMMARY_ITEMS.map((item, index) => {
              const Icon = item.icon;
              return (
                <div
                  key={item.label}
                  className={`flex items-start justify-between gap-4 p-5 ${index > 0 ? "border-t sm:border-l sm:border-t-0" : ""} ${index === 2 ? "sm:border-l-0 xl:border-l" : ""}`}
                >
                  <div>
                    <p className="text-muted-foreground text-sm">{item.label}</p>
                    <p className="mt-1 text-2xl font-semibold tracking-tight">{item.value}</p>
                    <p className="text-muted-foreground mt-1 text-xs">{item.detail}</p>
                  </div>
                  <div className="bg-muted rounded-lg p-2">
                    <Icon className="text-muted-foreground size-4" aria-hidden="true" />
                  </div>
                </div>
              );
            })}
          </CardContent>
        </Card>
      </section>

      <section className="grid gap-6 xl:grid-cols-12" aria-label="Pipeline 운영 현황">
        <div className="xl:col-span-8">
          <PipelineThroughputChart />
        </div>
        <Card className="xl:col-span-4">
          <CardHeader className="border-b">
            <div className="flex items-start justify-between gap-3">
              <div>
                <CardTitle>전체 Pipeline</CardTitle>
                <CardDescription>단계 순서와 대기량을 함께 확인합니다.</CardDescription>
              </div>
              <StatusBadge tone="running">실행 중</StatusBadge>
            </div>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="bg-muted flex items-center justify-between rounded-lg p-4">
              <div>
                <p className="text-muted-foreground text-xs">현재 병목</p>
                <p className="mt-1 font-semibold">의미분석</p>
              </div>
              <div className="text-right">
                <p className="text-2xl font-semibold">35</p>
                <p className="text-muted-foreground text-xs">대기 건</p>
              </div>
            </div>
            <div className="space-y-4">
              {PIPELINE_STAGES.map((stage, index) => (
                <div key={stage.name} className="relative pl-7">
                  {index < PIPELINE_STAGES.length - 1 ? (
                    <span className="bg-border absolute bottom-[-20px] left-2.5 top-5 w-px" />
                  ) : null}
                  <span
                    className={`absolute left-1.5 top-1 size-2 rounded-full ${stage.status === "실패" ? "bg-destructive" : stage.status === "대기" ? "bg-muted-foreground" : "bg-primary"}`}
                  />
                  <div className="mb-2 flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium">{stage.name}</span>
                      <PipelineStatusBadge status={stage.status} />
                    </div>
                    <span className="text-muted-foreground text-xs">{stage.waiting}건 대기</span>
                  </div>
                  <Progress
                    value={stage.progress}
                    aria-label={`${stage.name} ${stage.progress}%`}
                    className="h-1.5"
                  />
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </section>

      <section className="grid gap-6 xl:grid-cols-12" aria-label="운영 세부 현황">
        <Card className="xl:col-span-4">
          <CardHeader>
            <CardTitle>Governance 요약</CardTitle>
            <CardDescription>거버넌스 정책 검토와 판정 상태입니다.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="flex items-center justify-between border-b pb-5">
              <div className="flex items-center gap-3">
                <Clock3 className="text-muted-foreground size-5" />
                <div>
                  <p className="text-sm font-medium">검토 대기</p>
                  <p className="text-muted-foreground text-xs">최장 2시간 14분</p>
                </div>
              </div>
              <span className="text-2xl font-semibold">3건</span>
            </div>
            <div>
              <div className="mb-3 flex items-center justify-between">
                <p className="text-sm font-medium">정책 판정</p>
                <Badge variant="destructive">차단율 3.1%</Badge>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="bg-muted rounded-lg p-3">
                  <p className="text-muted-foreground text-xs">차단</p>
                  <p className="mt-1 text-lg font-semibold">4건</p>
                </div>
                <div className="bg-muted rounded-lg p-3">
                  <p className="text-muted-foreground text-xs">조건부</p>
                  <p className="mt-1 text-lg font-semibold">12건</p>
                </div>
              </div>
            </div>
            <div className="flex items-center justify-between border-t pt-5">
              <div>
                <p className="text-sm font-medium">정책 최신성</p>
                <p className="text-muted-foreground text-xs">구버전 처리 2건</p>
              </div>
              <Badge variant="secondary">v1.8</Badge>
            </div>
          </CardContent>
        </Card>

        <Card className="xl:col-span-8">
          <CardHeader className="flex-row items-start justify-between">
            <div>
              <CardTitle>조치 필요</CardTitle>
              <CardDescription>운영자가 확인하거나 후속 조치할 항목입니다.</CardDescription>
            </div>
            <Badge variant="secondary">3건</Badge>
          </CardHeader>
          <CardContent className="p-0">
            <DataTable
              rows={ACTION_ITEMS}
              rowKey={(item) => item.target}
              columnCount={6}
              // 카드가 이미 테두리를 갖는다. 여기서 또 그리면 선이 두 줄이 된다.
              flush
              empty="조치할 항목이 없습니다."
              head={
                <>
                  <TableHead>구분</TableHead>
                  <TableHead>대상</TableHead>
                  <TableHead>내용</TableHead>
                  <TableHead>상태</TableHead>
                  <TableHead>발생</TableHead>
                  <TableHead className="text-right">작업</TableHead>
                </>
              }
              renderRow={(item) => (
                <>
                  <TableCell className="font-medium">{item.type}</TableCell>
                  <TableCell>{item.target}</TableCell>
                  <TableCell className="text-muted-foreground">{item.issue}</TableCell>
                  <TableCell>
                    <Badge variant={item.status === "실패" ? "destructive" : "secondary"}>
                      {item.status}
                    </Badge>
                  </TableCell>
                  <TableCell>{item.time}</TableCell>
                  <TableCell className="text-right">
                    <Button variant="outline" size="sm">
                      확인
                    </Button>
                  </TableCell>
                </>
              )}
            />
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
