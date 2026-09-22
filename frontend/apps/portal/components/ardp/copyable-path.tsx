import { CopyButton } from "@/components/ardp/copy-button";

/** 긴 경로의 말줄임, 전체 선택과 복사 버튼을 함께 제공한다. */
export function CopyablePath({ value }: { value: string | null | undefined }) {
  if (value == null) return <span className="text-muted-foreground">—</span>;

  return (
    <span className="group/copy flex min-w-0 items-center gap-1">
      <span className="min-w-0 flex-1 cursor-text select-all truncate" title={value}>
        {value}
      </span>
      <CopyButton value={value} label="저장 경로" />
    </span>
  );
}
