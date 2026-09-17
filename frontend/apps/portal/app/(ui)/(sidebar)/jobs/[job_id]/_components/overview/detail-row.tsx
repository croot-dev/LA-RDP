"use client";

import { CopyButton } from "@/components/ardp/copy-button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { TableCell } from "@/components/ui/table";

/** 여러 섹션이 같은 라벨 폭으로 정렬되도록 공유하는 `dl` 클래스. */
export const detailGrid = "grid gap-y-1.5 text-xs";

/** 카드 제목보다 한 단계 낮은 그룹 라벨. */
export const groupLabel = "text-muted-foreground text-xs font-medium";

/** {@link DetailRow} 의 props. */
export interface DetailRowProps {
  label: string;
  value: string;
  /** 복사 버튼 표시 여부. Host·경로처럼 다른 곳에 옮겨 적는 값에만 사용 */
  copyable?: boolean;
}

/** 접속 정보 한 줄. 라벨과 값을 고정 폭으로 정렬. */
export function DetailRow({ label, value, copyable = false }: DetailRowProps) {
  return (
    <div className="group/copy grid grid-cols-[84px_minmax(0,1fr)] items-baseline gap-2">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="flex min-w-0 items-baseline gap-1">
        <span className="min-w-0 break-all">{value}</span>
        {copyable ? <CopyButton value={value} label={label} /> : null}
      </dd>
    </div>
  );
}

/** 값과 복사 버튼을 담는 표 셀. 버튼은 행에 hover 하거나 포커스가 올 때만 나타남. */
export function CopyCell({ label, value }: { label: string; value: string }) {
  return (
    <TableCell>
      <span className="group/copy flex items-center gap-1">
        <span className="min-w-0 break-all">{value}</span>
        <CopyButton value={value} label={label} />
      </span>
    </TableCell>
  );
}

/**
 * JSON 값을 Popover 로 보여주는 표 셀.
 *
 * @remarks
 * 계약이 해석하지 않고 그대로 내는 값(`config` 등)은 키가 유형마다 달라 표의 칸으로
 * 펼 수 없다. 셀에는 「보기」만 두고 원문을 띄운다.
 *
 * @param label - 스크린리더용 대상 이름
 * @param value - 표시할 객체. 그대로 직렬화
 */
export function JsonCell({ label, value }: { label: string; value: unknown }) {
  const text = JSON.stringify(value, null, 2);
  return (
    <TableCell>
      <Popover>
        <PopoverTrigger className="text-primary rounded hover:underline focus-visible:outline-2">
          보기
        </PopoverTrigger>
        <PopoverContent align="start" className="w-80 p-0">
          <div className="flex items-center justify-between gap-2 border-b px-3 py-2">
            <span className="text-xs font-medium">{label}</span>
            <CopyButton value={text} label={label} className="opacity-100" />
          </div>
          <pre className="max-h-72 overflow-auto p-3 text-xs leading-5">{text}</pre>
        </PopoverContent>
      </Popover>
    </TableCell>
  );
}
