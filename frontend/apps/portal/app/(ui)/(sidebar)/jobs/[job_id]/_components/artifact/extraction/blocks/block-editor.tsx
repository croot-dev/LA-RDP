"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

/** 블록 텍스트를 편집하고 현재 화면에 적용한다. 취소 시 초안은 버린다. */
export function BlockEditor({
  blockId,
  text,
  onApply,
  onCancel,
}: {
  blockId: string;
  text: string;
  onApply: (text: string) => void;
  onCancel: () => void;
}) {
  const [draft, setDraft] = useState(text);
  const textarea = useRef<HTMLTextAreaElement>(null);
  const changed = draft !== text;

  useEffect(() => {
    textarea.current?.focus();
  }, []);

  return (
    <form
      aria-label={`${blockId} 내용 수정`}
      className="space-y-1.5"
      onSubmit={(event) => {
        event.preventDefault();
        if (changed) onApply(draft);
      }}
      onKeyDown={(event) => {
        if (event.nativeEvent.isComposing) return;
        if (event.key === "Escape") {
          event.preventDefault();
          event.stopPropagation();
          onCancel();
        } else if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
          event.preventDefault();
          event.stopPropagation();
          if (changed) onApply(draft);
        }
      }}
    >
      <Textarea
        ref={textarea}
        aria-label={`${blockId} 내용`}
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        rows={Math.min(10, Math.max(2, draft.split("\n").length))}
        className="bg-background max-h-60 min-h-0 resize-y px-2 py-1 text-sm leading-6 shadow-none focus-visible:ring-1"
      />
      <div className="flex justify-end gap-1">
        <Button type="button" variant="ghost" size="xs" onClick={onCancel}>
          취소
        </Button>
        <Button
          type="submit"
          variant="secondary"
          size="xs"
          disabled={!changed}
          title="이 창에서만 적용"
        >
          적용
        </Button>
      </div>
    </form>
  );
}
