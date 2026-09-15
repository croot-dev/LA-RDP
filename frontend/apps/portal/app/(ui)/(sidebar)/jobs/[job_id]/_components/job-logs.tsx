"use client";

import { useLayoutEffect, useRef } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { cn } from "@/lib/utils";

// 로그 API 연결 전 화면 확인용 일반 텍스트.
const SAMPLE_LOG = `10:24:01.032  INFO   모듈 실행 요청을 받았습니다.
10:24:01.048  INFO   실행 환경과 입력 경로를 확인합니다.
10:24:01.126  INFO   입력 데이터 검증이 완료되었습니다.
10:24:01.204  INFO   처리 대상 120건을 불러왔습니다.
10:24:01.235  INFO   모듈 처리를 시작합니다.
10:24:03.412  INFO   처리 진행: 30 / 120
10:24:05.680  INFO   처리 진행: 60 / 120
10:24:07.921  INFO   처리 진행: 90 / 120
10:24:10.163  INFO   처리 진행: 120 / 120
10:24:10.240  INFO   처리 결과를 저장합니다.
10:24:10.512  INFO   결과 저장이 완료되었습니다.
10:24:10.538  INFO   모듈 처리가 완료되었습니다. (소요시간: 9.5초)`;

const SAMPLE_JOB_LOG = `10:24:00.000  INFO   [Job] 실행 요청을 받았습니다.
10:24:00.128  INFO   [Job] 파이프라인과 연결 설정을 확인했습니다.
10:24:01.032  INFO   [수집] 모듈 처리를 시작합니다.
10:24:10.538  INFO   [수집] 대상 120건 수집이 완료되었습니다.
10:24:10.612  INFO   [추출] 텍스트 추출을 시작합니다.
10:25:32.284  INFO   [추출] 대상 120건 처리가 완료되었습니다.
10:25:32.410  INFO   [의미분석] 의미분석을 시작합니다.
10:27:14.632  INFO   [의미분석] 분석 결과를 저장했습니다.
10:27:14.740  INFO   [관계분석] 관계분석을 시작합니다.
10:29:08.120  INFO   [관계분석] 분석 결과를 저장했습니다.
10:29:08.245  INFO   [패키징] 데이터 패키지 생성을 시작합니다.
10:29:12.416  INFO   [패키징] 패키지 생성이 완료되었습니다.
10:29:13.820  INFO   [패키징] 목적지 발행이 완료되었습니다.
10:29:13.942  INFO   [Job] 모든 STEP의 처리가 완료되었습니다.`;

export function JobLogDialog({ jobId, stepLabel }: { jobId: string; stepLabel: string }) {
  const title = `${stepLabel} 처리 이력`;
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button
          type="button"
          variant="link"
          size="sm"
          className="h-auto px-0 py-1 text-xs"
          aria-label={`${title} 보기`}
        >
          처리 이력
        </Button>
      </DialogTrigger>
      <DialogContent className="gap-0 overflow-hidden p-0 sm:max-w-3xl">
        <DialogHeader className="gap-1.5 px-6 py-5 text-left">
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>JOB-{jobId} · 선택한 STEP의 모듈 처리 로그입니다.</DialogDescription>
        </DialogHeader>
        <LogViewer text={SAMPLE_LOG} label={`${title} 샘플 로그`} />
        <DialogFooter className="flex-row items-center justify-between border-t px-6 py-3 sm:justify-between">
          <span className="text-muted-foreground text-xs">최신 로그가 아래에 표시됩니다.</span>
          <DialogClose asChild>
            <Button type="button" variant="outline" size="sm">
              닫기
            </Button>
          </DialogClose>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function JobLogPanel({ jobId }: { jobId: string }) {
  return (
    <Card className="gap-0 overflow-hidden py-0 shadow-none">
      <CardHeader className="gap-1.5 px-6 py-5">
        <CardTitle>전체 처리 이력</CardTitle>
        <CardDescription>
          JOB-{jobId} · 전체 STEP의 처리 로그를 시간순으로 확인합니다.
        </CardDescription>
      </CardHeader>
      <LogViewer text={SAMPLE_JOB_LOG} label="Job 전체 샘플 처리 로그" expanded />
      <p className="text-muted-foreground border-t px-6 py-3 text-xs">
        최신 로그가 아래에 표시됩니다. 이전 이력은 위로 스크롤해 확인하세요.
      </p>
    </Card>
  );
}

function LogViewer({
  text,
  label,
  expanded = false,
}: {
  text: string;
  label: string;
  expanded?: boolean;
}) {
  const scrollRef = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const viewport = scrollRef.current;
    if (viewport) viewport.scrollTop = viewport.scrollHeight;
  }, [text]);

  return (
    <div className="min-h-0 min-w-0 overflow-hidden">
      <div className="bg-muted/30 flex items-center justify-between border-y px-6 py-2 text-xs">
        <span className="text-muted-foreground">실행 로그</span>
        <span className="text-muted-foreground">샘플 데이터</span>
      </div>
      <div
        ref={scrollRef}
        tabIndex={0}
        role="region"
        aria-label={label}
        className={cn(
          "bg-muted/20 focus-visible:ring-ring min-h-0 overflow-x-auto overflow-y-scroll overscroll-contain outline-none [scrollbar-gutter:stable] focus-visible:ring-2 focus-visible:ring-inset",
          expanded ? "h-96 max-h-[60dvh]" : "h-72 max-h-[45dvh]",
        )}
      >
        <pre className="m-0 flex min-h-full w-max min-w-full items-end p-6 font-mono text-xs leading-7">
          <code>{text}</code>
        </pre>
      </div>
    </div>
  );
}
