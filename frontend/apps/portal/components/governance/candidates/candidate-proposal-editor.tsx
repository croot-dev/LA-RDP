"use client";

import { useQuery } from "@tanstack/react-query";
import { Loader2, Pencil } from "lucide-react";
import { useId } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { CandidateDetail } from "@/lib/api/candidates";
import { expressionTypesQueryOptions } from "@/lib/queries/terms";
import { KIND_LABEL } from "./candidate-labels";
import { CandidateProposal } from "./candidate-proposal";
import type { CandidateEditor, CandidateProposalDraft } from "./use-candidate-editor";

export function CandidateProposalSection({
  data,
  domainLabel,
  editor,
  disabled = false,
}: {
  data: CandidateDetail;
  domainLabel: string;
  editor: CandidateEditor;
  disabled?: boolean;
}) {
  return (
    <section className="space-y-3" aria-label="제안 내용">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">제안 내용</h3>
        {editor.canEdit && !editor.editing && (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            disabled={disabled || editor.busy}
            onClick={editor.start}
          >
            <Pencil className="size-3.5" />
            수정
          </Button>
        )}
      </div>
      {editor.draft ? (
        <CandidateProposalForm
          data={data}
          domainLabel={domainLabel}
          draft={editor.draft}
          editor={editor}
          disabled={disabled}
        />
      ) : (
        <CandidateProposal data={data} domainLabel={domainLabel} />
      )}
    </section>
  );
}

function CandidateProposalForm({
  data,
  domainLabel,
  draft,
  editor,
  disabled,
}: {
  data: CandidateDetail;
  domainLabel: string;
  draft: CandidateProposalDraft;
  editor: CandidateEditor;
  disabled: boolean;
}) {
  const id = useId();
  const expression = data.candidate_type === "EXPRESSION";
  const types = useQuery({ ...expressionTypesQueryOptions(), enabled: expression });
  const typesUnavailable = expression && (types.isPending || types.isError);
  const validType = !expression || types.data?.some((type) => type.code === draft.detail);

  return (
    <div className="space-y-3">
      {data.target_term_id !== null && (
        <div className="space-y-2 border-l-2 py-1 pl-3 text-sm">
          <p className="text-muted-foreground text-xs">대상 표준 용어</p>
          <p className="break-words font-medium">
            {data.target_term_nm}{" "}
            <span className="text-muted-foreground font-normal">#{data.target_term_id}</span>
          </p>
          {data.target_term_status !== "ACTIVE" && (
            <p className="text-status-review text-xs">
              대상 용어가 활성 상태가 아닙니다. 이 {KIND_LABEL[data.candidate_type]}을 승인해도
              용어가 활성화되어야 판정에 사용됩니다.
            </p>
          )}
        </div>
      )}
      <fieldset disabled={disabled || editor.busy} className="space-y-3">
        <div className="space-y-1.5">
          <Label htmlFor={`${id}-name`}>
            {expression ? "등록 표현" : "용어명"}
            {!expression && <span className="text-muted-foreground font-normal">(읽기 전용)</span>}
          </Label>
          <Input
            id={`${id}-name`}
            value={draft.name}
            readOnly={!expression || !editor.canEdit}
            className={!expression ? "bg-muted/30" : undefined}
            maxLength={200}
            autoFocus={expression}
            onChange={(event) => editor.changeDraft({ name: event.target.value })}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor={`${id}-domain`}>
            도메인 <span className="text-muted-foreground font-normal">(읽기 전용)</span>
          </Label>
          <Input id={`${id}-domain`} value={domainLabel} readOnly className="bg-muted/30" />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor={`${id}-detail`}>{expression ? "표현 유형" : "설명"}</Label>
          {expression ? (
            <Select
              value={draft.detail}
              onValueChange={(detail) => editor.changeDraft({ detail })}
              disabled={typesUnavailable || !editor.canEdit}
            >
              <SelectTrigger id={`${id}-detail`}>
                <SelectValue placeholder="표현 유형 선택" />
              </SelectTrigger>
              <SelectContent>
                {types.data?.map((type) => (
                  <SelectItem key={type.code} value={type.code}>
                    {type.code}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : (
            <Textarea
              id={`${id}-detail`}
              value={draft.detail}
              readOnly={!editor.canEdit}
              autoFocus
              onChange={(event) => editor.changeDraft({ detail: event.target.value })}
            />
          )}
        </div>
        {expression && types.isPending && (
          <p role="status" className="text-muted-foreground flex items-center gap-1.5 text-xs">
            <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
            표현 유형을 불러오는 중…
          </p>
        )}
        {expression && types.isError && (
          <div role="alert" className="space-y-2">
            <p className="text-destructive text-xs">표현 유형을 불러오지 못했습니다.</p>
            <Button type="button" size="sm" variant="outline" onClick={() => void types.refetch()}>
              다시 시도
            </Button>
          </div>
        )}
        {!editor.canEdit && (
          <p role="alert" className="text-status-review text-xs">
            검토 상태가 변경되어 수정할 수 없습니다. 취소 후 최신 내용을 확인해 주세요.
          </p>
        )}
        {editor.error && (
          <p role="alert" className="text-destructive text-sm">
            {editor.error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" size="sm" onClick={editor.cancel}>
            취소
          </Button>
          <Button
            type="button"
            size="sm"
            disabled={
              !editor.canEdit ||
              !draft.name.trim() ||
              !draft.detail.trim() ||
              typesUnavailable ||
              !validType
            }
            onClick={() => void editor.save()}
          >
            {editor.busy && <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />}
            {editor.busy ? "저장 중…" : "수정 저장"}
          </Button>
        </div>
      </fieldset>
    </div>
  );
}
