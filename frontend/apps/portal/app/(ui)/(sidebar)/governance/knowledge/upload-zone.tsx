"use client";

import { useQuery } from "@tanstack/react-query";
import { CircleAlert, FileText, Loader2, Upload, X } from "lucide-react";
import { useId, useRef, useState, type DragEvent, type ReactNode } from "react";

import { Field } from "@/components/ardp/field";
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
import { Input } from "@/components/ui/input";
import { detailOf } from "@/lib/api/client";
import { formatBytes } from "@/lib/format";
import { gdUploadRulesQueryOptions, useCreateGdGroup } from "@/lib/queries/gd-groups";
import { cn } from "@/lib/utils";

import { maxSizeLabel, suffixLabel, validateKnowledgeFiles } from "./knowledge-model";

export function KnowledgeUploadZone({
  children,
  embeddingModel,
  outputUri,
  open,
  onOpenChange,
}: {
  children: ReactNode;
  embeddingModel: string;
  outputUri: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const nameId = useId();
  const fileInput = useRef<HTMLInputElement>(null);
  const { toast } = useToast();
  const dragDepth = useRef(0);
  const [dragging, setDragging] = useState(false);
  const modalDragDepth = useRef(0);
  const [modalDragging, setModalDragging] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [name, setName] = useState("");
  const [progress, setProgress] = useState("");
  /** 파일 검증 실패 문구. 요청 실패는 `create.error` 로 받는다. */
  const [error, setError] = useState("");
  /** 앞선 시도에서 만든 그룹. 실패 후 다시 누르면 같은 그룹에 이어서 올린다. */
  const [groupId, setGroupId] = useState<number>();
  const create = useCreateGdGroup();
  const { data: rules } = useQuery(gdUploadRulesQueryOptions());
  const validate = (selected: File[]) => validateKnowledgeFiles(selected, rules);
  const pending = create.isPending;
  const failure = error || (create.error ? detailOf(create.error) : "");

  const close = () => {
    dragDepth.current = 0;
    modalDragDepth.current = 0;
    setDragging(false);
    setModalDragging(false);
    setFiles([]);
    setName("");
    setError("");
    setGroupId(undefined);
    create.reset();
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
    const validationError = validate(nextFiles);
    if (validationError) {
      setError(validationError);
      return;
    }
    setError("");
    setFiles(nextFiles);
  };

  function upload() {
    if (pending || !files.length || !name.trim()) return;
    const validationError = validate(files);
    setError(validationError ?? "");
    if (validationError) return;
    create.mutate(
      { name: name.trim(), files, groupId, onCreated: setGroupId, onProgress: setProgress },
      { onSuccess: close, onSettled: () => setProgress("") },
    );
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
        if (pending || open) return;
        const dropped = droppedFiles(event);
        if (!dropped) return;
        const validationError = validate(dropped);
        if (validationError) {
          toast({ type: "error", title: validationError });
          return;
        }
        setError("");
        setFiles(dropped);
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
          if (pending) return;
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
            if (pending) return;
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
            event.dataTransfer.dropEffect = pending ? "none" : "copy";
          }}
          onDrop={(event) => {
            event.stopPropagation();
            if (!event.dataTransfer.types.includes("Files")) return;
            event.preventDefault();
            modalDragDepth.current = 0;
            setModalDragging(false);
            if (pending) return;
            const dropped = droppedFiles(event);
            if (dropped) addFiles(dropped);
          }}
          onEscapeKeyDown={(event) => {
            if (pending) event.preventDefault();
          }}
          onInteractOutside={(event) => {
            if (pending) event.preventDefault();
          }}
        >
          <DialogHeader>
            <DialogTitle>지식 생성</DialogTitle>
            <DialogDescription>
              <>
                선택한 파일을 업로드하고 지식 그룹을 생성합니다.
                <br />
                생성 진행 상태는 지식 목록에서 확인할 수 있습니다.
              </>
            </DialogDescription>
          </DialogHeader>
          <Field id={nameId} label="지식 그룹 이름" required>
            <Input
              id={nameId}
              value={name}
              maxLength={200}
              disabled={pending || groupId !== undefined}
              onChange={(event) => setName(event.target.value)}
            />
          </Field>
          <input
            ref={fileInput}
            type="file"
            multiple
            accept={rules?.suffixes.join(",")}
            className="hidden"
            onChange={(event) => {
              const selected = Array.from(event.target.files ?? []);
              event.target.value = "";
              addFiles(selected);
            }}
          />
          <section aria-label="업로드 파일" className="min-w-0 space-y-2">
            <Button
              type="button"
              variant="outline"
              disabled={pending}
              onClick={() => fileInput.current?.click()}
              className={cn(
                "hover:border-primary/60 hover:bg-primary/5 hover:text-foreground h-auto w-full flex-col gap-1.5 whitespace-normal rounded-lg border-dashed px-4 py-5 text-center shadow-none",
                modalDragging &&
                  "border-primary dark:border-primary bg-primary/10 ring-primary/20 ring-2",
              )}
            >
              <span className="bg-primary/10 text-primary flex size-9 items-center justify-center rounded-full">
                <Upload aria-hidden="true" className="size-4" />
              </span>
              <span className="text-sm font-medium">
                {modalDragging ? "파일을 놓으면 추가됩니다" : "클릭하거나 파일을 끌어 놓으세요"}
              </span>
              <span className="text-muted-foreground text-xs">
                {rules
                  ? `${suffixLabel(rules)} · 파일당 최대 ${maxSizeLabel(rules)} · 여러 개 가능`
                  : "여러 개 가능"}
              </span>
            </Button>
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
          {failure && (
            <p role="alert" className="text-destructive flex items-start gap-2 text-sm">
              <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              <span className="min-w-0">{failure}</span>
            </p>
          )}
          <DialogFooter>
            <Button variant="outline" disabled={pending} onClick={close}>
              취소
            </Button>
            <Button
              variant="default"
              disabled={pending || !files.length || !name.trim()}
              onClick={upload}
            >
              {pending ? "처리 중…" : "지식 생성"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
