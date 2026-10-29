"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { DetailPageContainer } from "@/components/ardp/detail-page-container";
import { Field } from "@/components/ardp/field";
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
import type { TermCreate } from "@/lib/api/terms";
import { domainsQueryOptions } from "@/lib/queries/domains";
import { useCreateTerm } from "@/lib/queries/terms";

import { TermDetailSheet } from "../detail/term-detail-sheet";
import { TermNameField, TermDescriptionField } from "../term-fields";
import { createFromTermDraft, validateTermDraft } from "../term-form";

export function TermCreateButton() {
  const [open, setOpen] = useState(false);
  const [savedId, setSavedId] = useState<number | null>(null);

  return (
    <>
      <Button type="button" onClick={() => setOpen(true)}>
        + 용어 등록
      </Button>
      {open ? (
        <TermCreateSheet
          onClose={() => setOpen(false)}
          onSaved={(id) => {
            setOpen(false);
            setSavedId(id);
          }}
        />
      ) : null}
      <TermDetailSheet termId={savedId} onClose={() => setSavedId(null)} />
    </>
  );
}

function TermCreateSheet({
  onClose,
  onSaved,
}: {
  onClose: () => void;
  onSaved: (id: number) => void;
}) {
  const [draft, setDraft] = useState<TermCreate>({ domain_cd: "", term_nm: "", description: "" });
  const domains = useQuery(domainsQueryOptions);
  const create = useCreateTerm();
  const { errors, validate, clearField } = useFieldErrors(validateTermDraft);
  const { submitting, error, handleSubmit, clearError } = useFormSubmit(async () => {
    if (!validate(draft)) return;
    if (!domains.data?.some((domain) => domain.code === draft.domain_cd)) return;
    const saved = await create.mutateAsync(createFromTermDraft(draft));
    onSaved(saved.term_id);
  });

  function setField(key: keyof TermCreate, value: string) {
    setDraft((current) => ({ ...current, [key]: value }));
    clearField(key);
    clearError();
  }

  return (
    <DetailPageContainer
      open
      onClose={onClose}
      busy={submitting}
      closeOnBackdropClick={false}
      closeOnEscapeKeyDown={false}
      onSubmit={handleSubmit}
      title="용어 등록"
      description="도메인을 선택하고 표준용어의 이름과 정의를 입력해 주세요."
      footer={
        <>
          <Button
            type="submit"
            disabled={submitting || domains.isPending || domains.isError || !domains.data?.length}
          >
            {submitting ? "등록 중…" : "등록"}
          </Button>
          <Button type="button" variant="outline" disabled={submitting} onClick={onClose}>
            취소
          </Button>
        </>
      }
    >
      <section className="space-y-4">
        <h3 className="font-semibold">기본 정보</h3>
        <Field id="term-domain" label="Domain" required error={errors.domain_cd}>
          <Select
            value={draft.domain_cd}
            onValueChange={(value) => setField("domain_cd", value)}
            disabled={domains.isPending || domains.isError}
          >
            <SelectTrigger
              id="term-domain"
              className="w-full"
              aria-required="true"
              aria-invalid={Boolean(errors.domain_cd)}
              aria-describedby={errors.domain_cd ? "term-domain-error" : undefined}
            >
              <SelectValue
                placeholder={domains.isPending ? "도메인 불러오는 중…" : "도메인 선택"}
              />
            </SelectTrigger>
            <SelectContent>
              {domains.data?.map((domain) => (
                <SelectItem key={domain.code} value={domain.code}>
                  {domain.name || domain.code}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        {domains.isError ? (
          <div role="alert" className="text-destructive space-y-2 text-sm">
            <p>도메인 목록을 불러오지 못했습니다.</p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void domains.refetch()}
              disabled={domains.isFetching}
            >
              다시 시도
            </Button>
          </div>
        ) : !domains.isPending && !domains.data?.length ? (
          <p role="status" className="text-muted-foreground text-sm">
            등록 가능한 도메인이 없습니다.
          </p>
        ) : null}
        <TermNameField
          id="term-name"
          value={draft.term_nm}
          error={errors.term_nm}
          onChange={(value) => setField("term_nm", value)}
        />
        <p className="text-muted-foreground text-xs">
          같은 도메인에 이미 등록된 용어명은 사용할 수 없습니다.
        </p>
      </section>
      <section className="space-y-4 border-t pt-5">
        <h3 className="font-semibold">용어 정의</h3>
        <TermDescriptionField
          id="term-description"
          value={draft.description}
          error={errors.description}
          onChange={(value) => setField("description", value)}
        />
      </section>
      <p className="bg-muted/40 text-muted-foreground rounded-lg border p-4 text-sm">
        등록한 용어는 활성 상태로 바로 사용할 수 있습니다.
      </p>
      {error ? (
        <p role="alert" className="text-destructive text-sm">
          {error}
        </p>
      ) : null}
    </DetailPageContainer>
  );
}
