"use client";

import type { ClipboardEvent } from "react";

/** 여러 셀을 선택한 경우에는 브라우저의 기본 표 복사를 유지한다. */
function copyFilename(event: ClipboardEvent<HTMLSpanElement>, name: string) {
  const selection = window.getSelection();
  if (!selection?.anchorNode || !selection.focusNode) return;
  const element = event.currentTarget;
  if (!element.contains(selection.anchorNode) || !element.contains(selection.focusNode)) return;

  event.preventDefault();
  event.clipboardData.setData("text/plain", name);
}

/** 파일명 끝 6글자와 확장자를 남긴다. 드래그 선택·복사는 원본 전체를 사용한다. */
export function TruncatedFilename({ name }: { name: string }) {
  const dot = name.lastIndexOf(".");
  const hasExtension = dot > 0 && dot < name.length - 1;
  const stem = hasExtension ? name.slice(0, dot) : name;
  const extension = hasExtension ? name.slice(dot) : "";
  const characters = Array.from(stem);
  const prefix = characters.slice(0, -6).join("");
  const suffix = characters.slice(-6).join("") + extension;

  return (
    <span
      className="flex min-w-0 max-w-full cursor-text select-all"
      title={name}
      aria-label={name}
      onCopy={(event) => copyFilename(event, name)}
    >
      <span className="truncate" aria-hidden="true">
        {prefix}
      </span>
      {suffix ? (
        <span className="shrink-0" aria-hidden="true">
          {suffix}
        </span>
      ) : null}
    </span>
  );
}
