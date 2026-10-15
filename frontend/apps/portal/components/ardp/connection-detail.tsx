"use client";

import type { ReactNode } from "react";

import { CopyButton } from "@/components/ardp/copy-button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

/**
 * 여러 섹션이 같은 라벨 폭으로 정렬되도록 공유하는 `dl` 클래스.
 *
 * @remarks
 * 열을 여기서 정의해 {@link DetailRow} 가 `dt`·`dd` 를 그대로 낸다. 행마다 래퍼를 두면
 * 그 래퍼가 그리드 아이템이 되어 라벨 폭이 섹션마다 갈린다.
 */
export const detailGrid =
  "grid grid-cols-[84px_minmax(0,1fr)] items-start gap-x-2 gap-y-1.5 text-xs leading-5";

/** 카드 제목보다 한 단계 낮은 그룹 라벨. */
export const groupLabel = "text-muted-foreground text-xs font-medium";

/** {@link DetailRow} 의 props. */
export interface DetailRowProps {
  label: string;
  /** 원본 값. `children` 지정 시 표시 없이 복사에만 사용 */
  value: string;
  /** 복사 버튼 표시 여부. Host·경로처럼 다른 곳에 옮겨 적는 값에만 사용 */
  copyable?: boolean;
  /** 표시 모양. 미지정 시 `value` 그대로 표시 */
  children?: ReactNode;
}

/** 접속 정보 한 줄. 열 정의는 {@link detailGrid} 가 진다. */
export function DetailRow({ label, value, copyable = false, children }: DetailRowProps) {
  return (
    <>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="group/copy flex min-w-0 items-start gap-1 overflow-hidden">
        <span className="min-w-0 break-all">{children ?? value}</span>
        {/* 18px 버튼과 20px 줄 높이의 차. 없으면 첫 줄보다 살짝 올라붙는다. */}
        {copyable ? <CopyButton value={value} label={label} className="mt-px" /> : null}
      </dd>
    </>
  );
}

/** {@link JsonBlock} 의 props. */
export interface JsonBlockProps {
  /** 스크린리더용 대상 이름. 복사 버튼이 읽는다 */
  label: string;
  /** 문자열은 그대로 표시하고, 나머지 값은 JSON으로 직렬화 */
  value: unknown;
  className?: string;
}

/**
 * JSON 원문과 복사 버튼.
 *
 * @remarks
 * 계약이 해석하지 않고 그대로 내는 값(`config` 등)은 키가 유형마다 달라 라벨을 붙여
 * 펼 수 없다. 원문을 그대로 보인다.
 *
 * 복사 버튼은 `sticky`. 스크롤 영역 안에 그냥 두면 내용과 함께 밀려 사라진다.
 *
 * 비밀번호는 어떤 응답의 `config` 에도 미포함이라 그대로 노출해도 무방.
 */
export function JsonBlock({ label, value, className }: JsonBlockProps) {
  const text = typeof value === "string" ? value : JSON.stringify(value, null, 2);
  return (
    <pre
      className={cn(
        "group/copy bg-muted/50 max-h-48 min-w-0 overflow-auto rounded p-2 text-xs leading-5",
        className,
      )}
    >
      <CopyButton value={text} label={label} className="bg-muted/50 sticky top-0 float-right" />
      {text}
    </pre>
  );
}

/**
 * {@link JsonBlock} 을 띄우는 Popover. 표의 칸처럼 펼 자리가 없을 때 사용.
 *
 * @param label - 스크린리더용 대상 이름. Popover 제목으로도 표시
 * @param value - 표시할 값. 그대로 직렬화
 * @param trigger - 여는 글자. 기본값은 `보기`
 */
export function JsonPopover({
  label,
  value,
  trigger = "보기",
}: {
  label: string;
  value: unknown;
  trigger?: string;
}) {
  return (
    <Popover>
      <PopoverTrigger className="text-primary rounded hover:underline focus-visible:outline-2">
        {trigger}
      </PopoverTrigger>
      <PopoverContent align="start" className="w-80 space-y-2">
        <span className="text-xs font-medium">{label}</span>
        <JsonBlock label={label} value={value} className="max-h-72" />
      </PopoverContent>
    </Popover>
  );
}

/**
 * 접속 정보에서 Host·Port 한 줄.
 *
 * @remarks
 * 유형마다 `config` 의 키가 달라 둘 다 없을 수 있다. 그때는 호출부가 대체 표기를
 * 정하도록 빈 문자열을 반환한다.
 *
 * @param config - 접속 설정. 해석하지 않고 `host` · `port` 만 확인
 * @returns `host:port` 형식. 포트가 없으면 host 만, 둘 다 없으면 빈 문자열
 */
export function hostPortOf(config: Record<string, unknown> | null | undefined): string {
  const host = typeof config?.host === "string" ? config.host : "";
  if (!host) return "";
  const port = config?.port;
  return port == null ? host : `${host}:${String(port)}`;
}
