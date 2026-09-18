"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, LoaderCircle, XCircle } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { DetailPageContainer } from "@/components/ardp/detail-page-container";
import { Button } from "@/components/ui/button";
import { useFieldErrors } from "@/hooks/use-field-errors";
import { useFormSubmit, messageOf } from "@/hooks/use-form-submit";
import { testConnection, testSavedConnection, type ConnectionRow } from "@/lib/api/connections";
import { connectionTypesQueryOptions } from "@/lib/queries/connection-types";
import { useCreateConnection, useUpdateConnection } from "@/lib/queries/connections";

import { ConnectionFields } from "./connection-fields";
import {
  configFromDraft,
  createFromDraft,
  createRequestGuard,
  draftFromRow,
  emptyConnectionDraft,
  resetDraftForType,
  resetDraftForDirection,
  testPlanFor,
  updateFromDraft,
  validateConnectionDraft,
  type ConnectionDraft,
} from "./connection-form";

type TestState = { ok: boolean; message: string } | null;

export function ConnectionSheet({
  open,
  row,
  onClose,
  onSaved,
  fixedDirection,
}: {
  open: boolean;
  /** 수정 대상. `null` 이면 등록. */
  row: ConnectionRow | null;
  /** Job의 Source/Destination에서 진입한 경우 용도를 고정한다. */
  fixedDirection?: "source" | "destination";
  onClose: () => void;
  /**
   * 저장 성공 콜백. 인자는 등록·수정된 행.
   *
   * @remarks
   * 목록 갱신은 mutation 의 무효화가 처리하므로, 저장된 행이 따로 필요할 때만 전달.
   */
  onSaved?: (saved: ConnectionRow) => void;
}) {
  const editing = row !== null;
  const [draft, setDraft] = useState<ConnectionDraft>(() => emptyConnectionDraft(fixedDirection));
  const [testing, setTesting] = useState(false);
  const [testState, setTestState] = useState<TestState>(null);
  const [showPassword, setShowPassword] = useState(false);
  const { data: types = [] } = useQuery(connectionTypesQueryOptions);
  const testGuard = useRef(createRequestGuard());
  const create = useCreateConnection();
  const update = useUpdateConnection();

  // 비밀번호 필수 여부가 등록·수정에 따라 갈리므로 row 에 맞춰 검증기를 만든다.
  const validator = useCallback(
    (value: ConnectionDraft) => validateConnectionDraft(value, { passwordRequired: !editing }),
    [editing],
  );
  const { errors, validate, clearField, clearAll, setFieldError } =
    useFieldErrors<ConnectionDraft>(validator);

  const {
    submitting: busy,
    error,
    handleSubmit,
    clearError,
  } = useFormSubmit(async () => {
    const valid = validate(draft);
    if (!valid || testing) return;

    const saved = row
      ? await update.mutateAsync({ id: row.connection_id, input: updateFromDraft(valid, row) })
      : await create.mutateAsync(createFromDraft(valid));

    onSaved?.(saved);
    onClose();
  });

  useEffect(() => {
    testGuard.current.invalidate();
    if (!open) return;
    setDraft(row ? draftFromRow(row) : emptyConnectionDraft(fixedDirection));
    clearAll();
    clearError();
    setTestState(null);
    setShowPassword(false);
    setTesting(false);
  }, [open, row, fixedDirection, clearAll, clearError]);

  function setField<K extends keyof ConnectionDraft>(key: K, value: ConnectionDraft[K]) {
    setDraft((current) =>
      key === "direction_type"
        ? resetDraftForDirection(current, String(value))
        : { ...current, [key]: value },
    );
    if (key === "direction_type") clearAll();
    else clearField(key);
    setTestState(null);
    clearError();
    testGuard.current.invalidate();
    setTesting(false);
  }

  async function runTest() {
    const valid = validate(draft);
    if (!valid) return;

    // 접속 정보를 고쳤다면 고친 값으로 시험해야 한다. 커넥터에는 `고친 config +
    // 저장된 secret` 경로가 없어 비밀번호를 받아야 한다.
    const plan = testPlanFor(valid, row);
    if (plan === "needs-password") {
      setFieldError(
        "password",
        "접속 정보를 바꿨습니다. 수정한 값으로 시험하려면 비밀번호를 입력해 주세요.",
      );
      return;
    }

    setTesting(true);
    clearError();
    setTestState(null);
    const requestGeneration = testGuard.current.begin();
    try {
      const result =
        plan === "saved"
          ? await testSavedConnection(row!.connection_id)
          : await testConnection({
              connection_type: valid.connection_type,
              direction_type: valid.direction_type,
              config: { ...row?.config, ...configFromDraft(valid) },
              ...(valid.password ? { secret: valid.password } : {}),
            });
      if (testGuard.current.isCurrent(requestGeneration)) {
        // `code` 는 ok · unreachable · timeout · auth_failed · path_not_found 등.
        // `detail` 이 있으면 그것이 사람에게 더 쓸모 있다.
        setTestState({
          ok: result.connected,
          message:
            plan === "saved"
              ? `${result.detail ?? result.code} (저장된 접속 정보 기준)`
              : (result.detail ?? result.code),
        });
      }
    } catch (cause) {
      if (testGuard.current.isCurrent(requestGeneration)) {
        setTestState({
          ok: false,
          message: messageOf(cause),
        });
      }
    } finally {
      if (testGuard.current.isCurrent(requestGeneration)) setTesting(false);
    }
  }

  // 등록·접속 정보 수정 시 서버가 연결과 권한을 검증한다. 별도 테스트는 선택 사항이다.

  function closeSheet() {
    if (busy) return;
    testGuard.current.invalidate();
    onClose();
  }

  return (
    <DetailPageContainer
      open={open}
      onClose={() => closeSheet()}
      busy={busy}
      closeOnBackdropClick={false}
      onSubmit={handleSubmit}
      title={editing ? "Connection 수정" : "Connection 등록"}
      description={
        editing
          ? "접속 정보를 변경한 뒤 연결 상태를 다시 확인해 주세요."
          : "Connection 용도와 접속 정보를 입력해 주세요."
      }
      footer={
        <>
          <Button type="submit" disabled={busy || testing}>
            {busy ? "저장 중…" : editing ? "변경사항 저장" : "등록"}
          </Button>
          <Button type="button" variant="outline" disabled={busy} onClick={() => closeSheet()}>
            취소
          </Button>
        </>
      }
    >
      <fieldset disabled={busy} className="space-y-5">
        <ConnectionFields
          draft={draft}
          errors={errors}
          editing={editing}
          directionLocked={fixedDirection !== undefined}
          showPassword={showPassword}
          types={types}
          onFieldChange={setField}
          onTypeChange={(type) => {
            setDraft((current) => resetDraftForType(current, type));
            clearAll();
            clearError();
            setTestState(null);
            testGuard.current.invalidate();
            setTesting(false);
          }}
          onTogglePassword={() => setShowPassword((shown) => !shown)}
        />
      </fieldset>

      <div className="space-y-3 border-t pt-5">
        <div className="flex items-center justify-between gap-4">
          <div>
            <h3 className="font-semibold">연결 테스트</h3>
            <p className="text-muted-foreground mt-1 text-xs">
              접속 정보 입력 후 연결 가능 여부를 확인합니다.
            </p>
          </div>
          <Button
            type="button"
            variant="outline"
            className="shrink-0"
            disabled={testing || busy}
            onClick={() => void runTest()}
          >
            {testing ? <LoaderCircle className="animate-spin" /> : <CheckCircle2 />}
            {testing ? "연결 확인 중…" : "연결 테스트"}
          </Button>
        </div>
        {testState ? (
          <div
            role="status"
            className={`bg-muted flex items-start gap-2 rounded-md border p-3 ${
              testState.ok ? "text-foreground" : "text-destructive"
            }`}
          >
            {testState.ok ? (
              <CheckCircle2 className="mt-0.5 size-4" />
            ) : (
              <XCircle className="mt-0.5 size-4" />
            )}
            <span>{testState.message}</span>
          </div>
        ) : null}
        {error ? (
          <p role="alert" className="text-destructive">
            {error}
          </p>
        ) : null}
      </div>
    </DetailPageContainer>
  );
}
