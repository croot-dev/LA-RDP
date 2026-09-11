import type { FieldErrors } from "@/hooks/use-field-errors";
import type { ExpressionCreate } from "@/lib/api/terms";

export function validateExpressionDraft(
  draft: ExpressionCreate,
  existing: readonly { expression: string }[],
  types: readonly { code: string }[],
): FieldErrors<ExpressionCreate> {
  const errors: FieldErrors<ExpressionCreate> = {};
  const expression = draft.expression.trim();
  if (!expression) errors.expression = "표현을 입력해 주세요.";
  else if (expression.length > 200) errors.expression = "표현은 200자 이내로 입력해 주세요.";
  else if (existing.some((item) => item.expression === expression))
    errors.expression = "이미 등록된 표현입니다. 기존 표현을 확인해 주세요.";
  if (!types.some((type) => type.code === draft.expression_type))
    errors.expression_type = "표현 유형을 선택해 주세요.";
  return errors;
}
