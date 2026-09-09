"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, LoaderCircle, XCircle } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { DetailPageContainer } from "@/components/ardp/detail-page-container";
import { Button } from "@/components/ui/button";
import { useFieldErrors } from "@/hooks/use-field-errors";
import { useFormSubmit } from "@/hooks/use-form-submit";
import { testConnection, testSavedConnection, type ConnectionRow } from "@/lib/api/connections";
import { connectionTypesQueryOptions } from "@/lib/queries/connection-types";
import { useCreateConnection, useUpdateConnection } from "@/lib/queries/connections";

import { ConnectionFields } from "./connection-fields";
import {
  configFromDraft,
  connectionChanged,
  createFromDraft,
  createRequestGuard,
  draftFromRow,
  emptyConnectionDraft,
  resetDraftForType,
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
}: {
  open: boolean;
  /** 수정 대상. `null` 이면 등록. */
  row: ConnectionRow | null;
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
  const [draft, setDraft] = useState<ConnectionDraft>(emptyConnectionDraft);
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
    if (!valid) return;

    const saved = row
      ? await update.mutateAsync({ id: row.connection_id, input: updateFromDraft(valid) })
      : await create.mutateAsync(createFromDraft(valid));

    onSaved?.(saved);
    onClose();
  });

  useEffect(() => {
    testGuard.current.invalidate();
    if (!open) return;
    setDraft(row ? draftFromRow(row) : emptyConnectionDraft());
    clearAll();
    clearError();
    setTestState(null);
    setShowPassword(false);
    setTesting(false);
  }, [open, row, clearAll, clearError]);

  function setField<K extends keyof ConnectionDraft>(key: K, value: ConnectionDraft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
    clearField(key);
    setTestState(null);
    clearError();
    testGuard.current.invalidate();
    setTesting(false);
  }

  async function runTest() {
    const valid = validate(draft);
    if (!valid) return;

    // 접속 정보를 고쳤다면 고친 값으로 시험해야 한다. 커넥터에는 「고친 config +
    // 저장된 secret」 경로가 없어 비밀번호를 받아야 한다.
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
              config: configFromDraft(valid),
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
          message: cause instanceof Error ? cause.message : String(cause),
        });
      }
    } finally {
      if (testGuard.current.isCurrent(requestGeneration)) setTesting(false);
    }
  }

  // 접속 정보를 바꿨다면 연결 테스트를 통과해야 저장할 수 있다. 이름·설명만 고쳤으면
  // 그대로 저장된다. 값을 다시 건드리면 `setField` 가 `testState` 를 지워 다시 잠긴다.
  const mustTest = connectionChanged(draft, row);
  const canSave = !mustTest || Boolean(testState?.ok);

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
          : "원천 시스템의 접속 정보를 입력하고 연결을 확인해 주세요."
      }
      footer={
        <>
          <Button type="button" variant="outline" disabled={busy} onClick={() => closeSheet()}>
            취소
          </Button>
          <Button type="submit" disabled={busy || testing || !canSave}>
            {busy ? "저장 중…" : editing ? "변경사항 저장" : "등록"}
          </Button>
        </>
      }
    >
      <ConnectionFields
        draft={draft}
        errors={errors}
        editing={editing}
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
