"use client";

import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";

export type DocumentMode = "rendered" | "text";

/** 원본 · 추출 결과 · 의미분석 결과에서 같은 표시 방식과 선택 상태를 사용한다. */
export function DocumentModeToggle({
  value,
  onChange,
  label,
}: {
  value: DocumentMode;
  onChange: (value: DocumentMode) => void;
  label: string;
}) {
  return (
    <ButtonGroup className="ml-auto shrink-0" aria-label={label}>
      {(
        [
          ["rendered", "문서 보기"],
          ["text", "Text"],
        ] as const
      ).map(([mode, text]) => (
        <Button
          key={mode}
          type="button"
          size="xs"
          variant={value === mode ? "secondary" : "outline"}
          aria-pressed={value === mode}
          onClick={() => onChange(mode)}
        >
          {text}
        </Button>
      ))}
    </ButtonGroup>
  );
}
