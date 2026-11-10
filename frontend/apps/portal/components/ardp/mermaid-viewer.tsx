"use client";

import type { Mermaid } from "mermaid";
import { useEffect, useId, useState } from "react";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";

let renderer: Promise<Mermaid> | undefined;

function loadRenderer() {
  renderer ??= import("mermaid").then(({ default: mermaid }) => {
    mermaid.initialize({
      startOnLoad: false,
      securityLevel: "strict",
      suppressErrorRendering: true,
      theme: "default",
      htmlLabels: false,
    });
    return mermaid;
  });
  return renderer;
}

/** Only diagram blocks load Mermaid. The source remains readable if rendering fails. */
export function MermaidViewer({ code }: { code: string }) {
  const id = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const [mode, setMode] = useState<"mermaid" | "text">("mermaid");
  const [result, setResult] = useState<{ image: string } | { error: true } | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function render() {
      let staging: HTMLDivElement | undefined;
      try {
        const mermaid = await loadRenderer();
        if (cancelled) return;
        // Keep temporary SVGs and parser error elements outside the document content.
        staging = document.createElement("div");
        staging.style.cssText = "position:fixed;left:-10000px;top:0;width:1200px;visibility:hidden";
        staging.setAttribute("aria-hidden", "true");
        document.body.append(staging);
        const { svg } = await mermaid.render(`mermaid-${id}`, code, staging);
        if (!cancelled)
          setResult({ image: `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}` });
      } catch {
        if (!cancelled) setResult({ error: true });
      } finally {
        staging?.remove();
      }
    }
    void render();
    return () => {
      cancelled = true;
    };
  }, [code, id]);

  return (
    <div className="my-3 min-w-0 rounded-md border" data-document-interactive>
      <div className="flex justify-end border-b px-3 py-2">
        <ButtonGroup aria-label="Mermaid 표시 방식">
          {(
            [
              ["mermaid", "Mermaid 보기"],
              ["text", "텍스트 보기"],
            ] as const
          ).map(([value, label]) => (
            <Button
              key={value}
              type="button"
              size="xs"
              variant={mode === value ? "secondary" : "outline"}
              aria-pressed={mode === value}
              onClick={() => setMode(value)}
            >
              {label}
            </Button>
          ))}
        </ButtonGroup>
      </div>
      {mode === "text" ? (
        <pre className="overflow-auto whitespace-pre-wrap break-words p-3 text-xs">
          <code>{code}</code>
        </pre>
      ) : result && "image" in result ? (
        <div className="overflow-auto rounded-b-md bg-white p-3">
          {/* Mermaid's SVG is displayed as an image, without active links or embedded HTML. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={result.image} alt="Mermaid 다이어그램" className="mx-auto h-auto w-full" />
        </div>
      ) : (
        <p className="text-muted-foreground px-3 py-2 text-xs" role="status">
          {result
            ? "다이어그램을 표시하지 못했습니다. 텍스트 보기에서 원문을 확인해 주세요."
            : "다이어그램을 불러오는 중…"}
        </p>
      )}
    </div>
  );
}
