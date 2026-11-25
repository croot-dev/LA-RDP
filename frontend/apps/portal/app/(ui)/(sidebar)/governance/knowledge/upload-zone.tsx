"use client";

import {
  CircleAlert,
  FileText,
  Loader2,
  Plus,
  RefreshCw,
  TriangleAlert,
  Upload,
  X,
} from "lucide-react";
import { useRef, useState, type DragEvent, type ReactNode } from "react";

import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { detailOf } from "@/lib/api/client";
import { formatBytes } from "@/lib/format";
import { cn } from "@/lib/utils";

import { uploadAndStartKnowledge } from "./knowledge-api";
import {
  KNOWLEDGE_BUILD_MODES,
  KNOWLEDGE_FILE_ACCEPT,
  KNOWLEDGE_JOB_STORAGE_KEY,
  validateKnowledgeFiles,
  type KnowledgeBuildMode,
} from "./knowledge-model";

export function KnowledgeUploadZone({
  children,
  embeddingModel,
  outputUri,
  activeJobId,
  open,
  onOpenChange,
  onStarted,
}: {
  children: ReactNode;
  embeddingModel: string;
  outputUri: string;
  activeJobId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onStarted: (jobId: string) => void;
}) {
  const busy = useRef(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const { toast } = useToast();
  const dragDepth = useRef(0);
  const [dragging, setDragging] = useState(false);
  const modalDragDepth = useRef(0);
  const [modalDragging, setModalDragging] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  // drag & drop 으로 열면 upsert 기본값, 버튼으로 열면 미선택 상태에서 직접 선택 필요
  const [mode, setMode] = useState<KnowledgeBuildMode | null>(null);
  const [pending, setPending] = useState(false);
  const [progress, setProgress] = useState("");
  const [error, setError] = useState("");

  const close = () => {
    dragDepth.current = 0;
    modalDragDepth.current = 0;
    setDragging(false);
    setModalDragging(false);
    setFiles([]);
    setMode(null);
    setError("");
    onOpenChange(false);
  };
  /** 끌어 놓은 파일 목록. 폴더가 섞여 있으면 안내 후 `null`. */
  const droppedFiles = (event: DragEvent) => {
    const items = Array.from(event.dataTransfer.items);
    if (items.some((item) => item.webkitGetAsEntry?.()?.isDirectory)) {
      toast({ type: "error", title: "폴더는 업로드할 수 없습니다. 파일만 선택해 주세요." });
      return null;
    }
    return Array.from(event.dataTransfer.files);
  };
  const addFiles = (selected: File[]) => {
    if (!selected.length) return;
    const nextFiles = [...files, ...selected];
    const validationError = validateKnowledgeFiles(nextFiles);
    if (validationError) {
      setError(validationError);
      return;
    }
    setError("");
    setFiles(nextFiles);
  };

  async function upload(files: File[]) {
    if (busy.current || !files.length) return;
    setError("");
    if (!mode) {
      setError("생성 방식을 선택해 주세요.");
      return;
    }
    if (!outputUri) {
      setError("ARDP_DCE_GOVERNANCE_PATH is not configured.");
      return;
    }
    if (!embeddingModel) {
      setError("ARDP_DCE_LLM_EMBEDDING_MODEL 환경변수를 설정해 주세요.");
      return;
    }
    const validationError = validateKnowledgeFiles(files);
    if (validationError) {
      setError(validationError);
      return;
    }
    busy.current = true;
    setPending(true);

    try {
      const jobId = await uploadAndStartKnowledge({
        files,
        outputUri,
        embeddingModel,
        mode,
        trackedJobId: activeJobId || window.localStorage.getItem(KNOWLEDGE_JOB_STORAGE_KEY) || "",
        onProgress: setProgress,
      });
      onStarted(jobId);
      close();
    } catch (cause) {
      setError(detailOf(cause));
    } finally {
      busy.current = false;
      setPending(false);
      setProgress("");
    }
  }

  return (
    <div
      className="relative"
      onDragEnter={(event) => {
        if (open) return;
        if (!event.dataTransfer.types.includes("Files")) return;
        event.preventDefault();
        dragDepth.current += 1;
        setDragging(true);
      }}
      onDragLeave={(event) => {
        event.preventDefault();
        dragDepth.current = Math.max(0, dragDepth.current - 1);
        if (dragDepth.current === 0) setDragging(false);
      }}
      onDragOver={(event) => {
        if (event.dataTransfer.types.includes("Files")) event.preventDefault();
      }}
      onDrop={(event) => {
        if (!event.dataTransfer.types.includes("Files")) return;
        event.preventDefault();
        dragDepth.current = 0;
        setDragging(false);
        // 모달은 포털이지만 React 이벤트는 여기까지 전파. 열린 모달 안의 드롭은 모달이 처리
        if (busy.current || open) return;
        const dropped = droppedFiles(event);
        if (!dropped) return;
        const validationError = validateKnowledgeFiles(dropped);
        if (validationError) {
          toast({ type: "error", title: validationError });
          return;
        }
        setError("");
        setFiles(dropped);
        setMode("upsert");
        onOpenChange(true);
      }}
    >
      {children}
      {dragging && !open && (
        <div className="bg-background/90 border-primary pointer-events-none absolute inset-0 z-50 flex items-center justify-center rounded-xl border-2 border-dashed">
          <p className="font-medium">
            {pending
              ? "업로드 처리 중입니다"
              : files.length
                ? "열린 모달에서 파일을 확인해 주세요"
                : "여기에 파일을 놓으세요"}
          </p>
        </div>
      )}
      <Dialog
        open={open}
        onOpenChange={(open) => {
          if (busy.current) return;
          if (open) onOpenChange(true);
          else close();
        }}
      >
        <DialogContent
          showCloseButton={!pending}
          onDragEnter={(event) => {
            event.stopPropagation();
            if (!event.dataTransfer.types.includes("Files")) return;
            event.preventDefault();
            if (busy.current) return;
            modalDragDepth.current += 1;
            setModalDragging(true);
          }}
          onDragLeave={(event) => {
            event.stopPropagation();
            modalDragDepth.current = Math.max(0, modalDragDepth.current - 1);
            if (!modalDragDepth.current) setModalDragging(false);
          }}
          onDragOver={(event) => {
            event.stopPropagation();
            if (!event.dataTransfer.types.includes("Files")) return;
            event.preventDefault();
            event.dataTransfer.dropEffect = busy.current ? "none" : "copy";
          }}
          onDrop={(event) => {
            event.stopPropagation();
            if (!event.dataTransfer.types.includes("Files")) return;
            event.preventDefault();
            modalDragDepth.current = 0;
            setModalDragging(false);
            if (busy.current) return;
            const dropped = droppedFiles(event);
            if (dropped) addFiles(dropped);
          }}
          onEscapeKeyDown={(event) => {
            if (busy.current) event.preventDefault();
          }}
          onInteractOutside={(event) => {
            if (busy.current) event.preventDefault();
          }}
        >
          <DialogHeader>
            <DialogTitle>지식 생성</DialogTitle>
            <DialogDescription>
              <>
                선택한 파일을 업로드하고 선택한 방식으로 지식을 생성합니다.
                <br />
                생성 진행 상태는 지식 목록에서 확인할 수 있습니다.
              </>
            </DialogDescription>
          </DialogHeader>
          <input
            ref={fileInput}
            type="file"
            multiple
            accept={KNOWLEDGE_FILE_ACCEPT}
            className="hidden"
            onChange={(event) => {
              const selected = Array.from(event.target.files ?? []);
              event.target.value = "";
              addFiles(selected);
            }}
          />
          <section aria-label="업로드 파일" className="min-w-0 space-y-2">
            <button
              type="button"
              disabled={pending}
              onClick={() => fileInput.current?.click()}
              className={cn(
                "border-border hover:border-primary/60 hover:bg-primary/5 focus-visible:ring-ring/50 flex w-full flex-col items-center gap-1.5 rounded-lg border border-dashed px-4 py-5 text-center transition-colors focus-visible:outline-none focus-visible:ring-[3px] disabled:pointer-events-none disabled:opacity-50",
                modalDragging && "border-primary bg-primary/10 ring-primary/20 ring-2",
              )}
            >
              <span className="bg-primary/10 text-primary flex size-9 items-center justify-center rounded-full">
                <Upload aria-hidden="true" className="size-4" />
              </span>
              <span className="text-sm font-medium">
                {modalDragging ? "파일을 놓으면 추가됩니다" : "클릭하거나 파일을 끌어 놓으세요"}
              </span>
              <span className="text-muted-foreground text-xs">
                MD · TXT · DOCX · PPTX · 파일당 최대 100 MB · 여러 개 가능
              </span>
            </button>
            {files.length > 0 && (
              <div className="rounded-lg border">
                <p className="text-muted-foreground flex justify-between border-b px-3 py-2 text-xs">
                  <span>파일 {files.length}개</span>
                  <span className="tabular-nums">
                    {formatBytes(files.reduce((sum, file) => sum + file.size, 0))}
                  </span>
                </p>
                <ul className="max-h-48 divide-y overflow-y-auto">
                  {files.map((file, index) => (
                    <li
                      key={`${file.name}-${index}`}
                      className="flex items-center gap-2 py-1.5 pl-3 pr-1.5 text-sm"
                    >
                      <FileText
                        aria-hidden="true"
                        className="text-muted-foreground size-4 shrink-0"
                      />
                      <span className="min-w-0 flex-1 truncate" title={file.name}>
                        {file.name}
                      </span>
                      <span
                        className="text-muted-foreground shrink-0 text-xs tabular-nums"
                        title={`${file.size.toLocaleString()} bytes`}
                      >
                        {formatBytes(file.size)}
                      </span>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon-xs"
                        disabled={pending}
                        aria-label={`${file.name} 제거`}
                        title="제거"
                        className="text-muted-foreground"
                        onClick={() =>
                          setFiles((current) => current.filter((_, position) => position !== index))
                        }
                      >
                        <X aria-hidden="true" />
                      </Button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>
          <fieldset disabled={pending} className="min-w-0 space-y-2">
            <legend className="mb-2 text-sm font-medium">생성 방식</legend>
            <div className="grid grid-cols-2 gap-2">
              {KNOWLEDGE_BUILD_MODES.map((option) => {
                const checked = mode === option.value;
                const Icon = option.value === "replace" ? RefreshCw : Plus;
                return (
                  <label
                    key={option.value}
                    className={cn(
                      "has-[:focus-visible]:ring-ring/50 relative flex cursor-pointer gap-2.5 rounded-lg border p-3 transition-colors has-[:focus-visible]:ring-[3px]",
                      checked
                        ? option.value === "replace"
                          ? "border-destructive bg-destructive/5"
                          : "border-primary bg-primary/5"
                        : "hover:bg-muted/50",
                    )}
                  >
                    <input
                      type="radio"
                      name="knowledge-build-mode"
                      value={option.value}
                      checked={checked}
                      onChange={() => setMode(option.value)}
                      className="sr-only"
                    />
                    <span
                      className={cn(
                        "mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-md",
                        checked
                          ? option.value === "replace"
                            ? "bg-destructive text-white"
                            : "bg-primary text-primary-foreground"
                          : "bg-muted text-muted-foreground",
                      )}
                    >
                      <Icon aria-hidden="true" className="size-3.5" />
                    </span>
                    <span className="min-w-0">
                      <span className="flex items-baseline gap-1.5 text-sm font-medium">
                        {option.title}
                        <span className="text-muted-foreground font-mono text-[11px] font-normal">
                          {option.value}
                        </span>
                      </span>
                      <span className="text-muted-foreground mt-0.5 block text-xs leading-relaxed">
                        {option.description}
                      </span>
                    </span>
                  </label>
                );
              })}
            </div>
            {mode === "replace" && (
              <p
                role="alert"
                className="border-destructive/30 bg-destructive/5 text-destructive flex items-start gap-2 rounded-md border px-3 py-2 text-xs"
              >
                <TriangleAlert aria-hidden="true" className="mt-px size-3.5 shrink-0" />
                기존 지식이 삭제되며 되돌릴 수 없습니다.
              </p>
            )}
          </fieldset>
          <dl className="bg-muted/40 grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1.5 rounded-lg px-3 py-2.5 text-xs">
            <dt className="text-muted-foreground">임베딩 모델</dt>
            <dd className="break-all font-mono">{embeddingModel || "설정되지 않음"}</dd>
            <dt className="text-muted-foreground">출력 경로</dt>
            <dd className="break-all font-mono">{outputUri || "설정되지 않음"}</dd>
          </dl>
          {pending && (
            <p role="status" className="text-muted-foreground flex items-center gap-2 text-sm">
              <Loader2 aria-hidden="true" className="size-4 shrink-0 animate-spin" />
              <span className="min-w-0 break-all">{progress}</span>
            </p>
          )}
          {error && (
            <p role="alert" className="text-destructive flex items-start gap-2 text-sm">
              <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              <span className="min-w-0">{error}</span>
            </p>
          )}
          <DialogFooter>
            <Button variant="outline" disabled={pending} onClick={close}>
              취소
            </Button>
            <Button
              variant={mode === "replace" ? "destructive" : "default"}
              disabled={pending || !files.length || !mode}
              onClick={() => void upload(files)}
            >
              {pending ? "처리 중…" : "지식 생성"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
