import type { FieldErrors } from "@/hooks/use-field-errors";
import type { TermCreate, TermUpdate } from "@/lib/api/terms";

export function validateTermDraft(draft: TermCreate): FieldErrors<TermCreate> {
  const errors: FieldErrors<TermCreate> = {};
  if (!draft.domain_cd.trim()) errors.domain_cd = "도메인을 선택해 주세요.";
  return { ...errors, ...validateTermUpdate(draft) };
}

export function validateTermUpdate(draft: TermUpdate): FieldErrors<TermUpdate> {
  const errors: FieldErrors<TermUpdate> = {};
  if (!draft.term_nm.trim()) errors.term_nm = "용어명을 입력해 주세요.";
  else if (draft.term_nm.trim().length > 200)
    errors.term_nm = "용어명은 200자 이내로 입력해 주세요.";
  if (!draft.description.trim()) errors.description = "용어의 정의와 설명을 입력해 주세요.";
  return errors;
}

export function createFromTermDraft(draft: TermCreate): TermCreate {
  return {
    domain_cd: draft.domain_cd.trim(),
    ...updateFromTermDraft(draft),
  };
}

export function updateFromTermDraft(draft: TermUpdate): TermUpdate {
  return {
    term_nm: draft.term_nm.trim(),
    description: draft.description.trim(),
  };
}
