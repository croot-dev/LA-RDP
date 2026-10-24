"use client";

import { ChevronDown, ChevronUp } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function RelationDescription({ description }: { description: string | null }) {
  const descriptionId = useId();
  const textRef = useRef<HTMLParagraphElement>(null);
  const [expanded, setExpanded] = useState(false);
  const [truncated, setTruncated] = useState(false);
  const text = description?.trim() ? description : "등록된 설명이 없습니다.";

  useEffect(() => {
    const element = textRef.current;
    if (!element) return;
    const measure = () => {
      const lineHeight = Number.parseFloat(getComputedStyle(element).lineHeight);
      setTruncated(element.scrollHeight > lineHeight * 4 + 1);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [text]);

  return (
    <div className="space-y-1.5">
      <div
        id={descriptionId}
        className={cn(expanded && "max-h-48 overflow-y-auto rounded-sm pr-2")}
        tabIndex={expanded ? 0 : undefined}
        role={expanded ? "region" : undefined}
        aria-label={expanded ? "전체 설명" : undefined}
      >
        <p
          ref={textRef}
          className={cn(
            "text-muted-foreground whitespace-pre-wrap break-words text-sm leading-relaxed [overflow-wrap:anywhere]",
            !expanded && "line-clamp-4",
          )}
        >
          {text}
        </p>
      </div>
      {truncated && (
        <Button
          variant="ghost"
          size="sm"
          className="-ml-2 h-7 px-2 text-xs"
          aria-expanded={expanded}
          aria-controls={descriptionId}
          onClick={() => setExpanded((value) => !value)}
        >
          {expanded ? "설명 접기" : "설명 더 보기"}
          {expanded ? <ChevronUp className="size-3.5" /> : <ChevronDown className="size-3.5" />}
        </Button>
      )}
    </div>
  );
}
