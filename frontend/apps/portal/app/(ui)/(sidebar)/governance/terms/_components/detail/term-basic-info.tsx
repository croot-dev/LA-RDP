"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Field } from "@/components/ardp/field";
import { StatusBadge } from "@/components/ardp/status-badge";
import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

import { useFieldErrors } from "@/hooks/use-field-errors";
import { useFormSubmit } from "@/hooks/use-form-submit";
import type { TermDetail, TermUpdate } from "@/lib/api/terms";
import { typography } from "@/lib/ui-presets";

import { domainsQueryOptions, getDomainLabel } from "../../../_lib/domains";
import { TermNameField, TermDescriptionField } from "../term-fields";
import { validateTermUpdate, updateFromTermDraft } from "../term-form";
import {
  EDITABLE_STATUS_OPTIONS,
  type EditableTermStatus,
  getStatusLabel,
  originTone,
  statusTone,
} from "../term-ui";

export function TermBasicInfo({
  term: data,
  onSave,
  onChangeStatus,
  onEditingChange,
}: {
  term: TermDetail;
  onSave: (input: TermUpdate) => Promise<void>;
  /** 상태는 별도 엔드포인트라 본문 수정과 따로 보낸다. */
  onChangeStatus: (status: EditableTermStatus) => Promise<void>;
  /** 편집 중인지 바깥에 알린다. 시트가 닫기를 되물을지 판단하는 근거 */
  onEditingChange?: (editing: boolean) => void;
}) {
  const [editing, setEditingState] = useState(false);
  const setEditing = (next: boolean) => {
    setEditingState(next);
    onEditingChange?.(next);
  };
  return (
    <section className="space-y-4" aria-label="기본 정보">
      <div className="flex items-center justify-between">
        <h3 className={typography.cardTitle}>기본 정보</h3>
        {!editing ? (
          <Button type="button" variant="outline" size="sm" onClick={() => setEditing(true)}>
            수정
          </Button>
        ) : null}
      </div>
      {/* 수정 중에는 읽기 내용을 모두 감춘다 — 고칠 수 없는 값까지 함께 보이면
          무엇이 편집 대상인지 흐려진다. */}
      {editing ? (
        <TermBasicInfoForm
          term={data}
          onSave={onSave}
          onChangeStatus={onChangeStatus}
          onClose={() => setEditing(false)}
        />
      ) : (
        <>
          <section className="space-y-2" aria-label="용어 및 설명">
            <h3 className={`${typography.sectionTitle} break-words [overflow-wrap:anywhere]`}>
              {data.term_nm}
            </h3>
            <p
              className={`${typography.body} whitespace-pre-wrap break-words [overflow-wrap:anywhere]`}
            >
              {data.description?.trim() ? data.description : "등록된 설명이 없습니다."}
            </p>
          </section>
          <TermMetaList term={data} />
        </>
      )}
    </section>
  );
}

/** 읽기 상태의 메타 표. */
function TermMetaList({ term: data }: { term: TermDetail }) {
  const domains = useQuery(domainsQueryOptions);
  return (
    <dl className="bg-muted/40 grid gap-x-8 gap-y-3 rounded-lg border p-4 sm:grid-cols-[auto_1fr_auto_1fr]">
      <dt className={typography.dataLabel}>Domain</dt>
      <dd className={typography.body}>{getDomainLabel(domains.data, data.domain_cd)}</dd>
      <dt className={typography.dataLabel}>상태</dt>
      <dd>
        <StatusBadge tone={statusTone(data.status)}>{getStatusLabel(data.status)}</StatusBadge>
      </dd>
      <dt className={typography.dataLabel}>출처</dt>
      <dd>
        <StatusBadge tone={originTone(data.origin)} dot={false}>
          {data.origin}
        </StatusBadge>
      </dd>
      <dt className={typography.dataLabel}>수정자</dt>
      <dd className={typography.body}>{data.updated_by}</dd>
      <dt className={typography.dataLabel}>수정일</dt>
      <dd className={`${typography.body} sm:col-span-3`}>
        {data.updated_at.slice(0, 16).replace("T", " ")}
      </dd>
    </dl>
  );
}

function TermBasicInfoForm({
  term,
  onSave,
  onChangeStatus,
  onClose,
}: {
  term: TermDetail;
  onSave: (input: TermUpdate) => Promise<void>;
  onChangeStatus: (status: EditableTermStatus) => Promise<void>;
  onClose: () => void;
}) {
  const [draft, setDraft] = useState({
    term_nm: term.term_nm,
    description: term.description,
  });
  //: 검토대기는 사람이 고르는 값이 아니라 선택지에 없다. 그대로 두면 빈 칸이 되므로
  //: 활성을 첫 제안으로 삼는다 — 검토를 통과시키는 것이 이 화면의 흔한 동작이다.
  const [status, setStatus] = useState<EditableTermStatus>(
    term.status === "CANDIDATE" ? "ACTIVE" : term.status,
  );
  const { errors, validate, clearField } = useFieldErrors(validateTermUpdate);
  const { toast } = useToast();
  const { submitting, error, handleSubmit, clearError } = useFormSubmit(async () => {
    if (!validate(draft)) return;
    await onSave(updateFromTermDraft(draft));
    // 상태는 안 바뀌었으면 보내지 않는다. 같은 값을 다시 쓰면 수정 이력만 늘어난다.
    if (status !== term.status) await onChangeStatus(status);
    toast({ type: "success", title: "기본정보를 수정했습니다." });
    onClose();
  });
  function setField(key: keyof TermUpdate, value: string) {
    setDraft((current) => ({ ...current, [key]: value }));
    clearField(key);
    clearError();
  }
  return (
    <form onSubmit={handleSubmit} aria-label="기본정보 수정">
      <fieldset disabled={submitting} className="space-y-4">
        <TermNameField
          id="term-edit-name"
          value={draft.term_nm}
          error={errors.term_nm}
          onChange={(value) => setField("term_nm", value)}
        />
        <TermDescriptionField
          id="term-edit-description"
          value={draft.description}
          error={errors.description}
          onChange={(value) => setField("description", value)}
          rows={5}
        />
        <Field id="term-edit-status" label="상태">
          <Select
            value={status}
            onValueChange={(next) => {
              setStatus(next as EditableTermStatus);
              clearError();
            }}
          >
            <SelectTrigger id="term-edit-status" className="w-40">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {EDITABLE_STATUS_OPTIONS.map((option) => (
                <SelectItem key={option.code} value={option.code}>
                  {option.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        {error ? (
          <p role="alert" className="text-destructive text-sm">
            {error}
          </p>
        ) : null}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" size="sm" onClick={onClose}>
            취소
          </Button>
          <Button type="submit" size="sm" disabled={submitting}>
            {submitting ? "저장 중…" : "저장"}
          </Button>
        </div>
      </fieldset>
    </form>
  );
}
