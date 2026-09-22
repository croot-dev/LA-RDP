"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, LoaderCircle, XCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { DetailPageContainer } from "@/components/ardp/detail-page-container";
import { Button } from "@/components/ui/button";
import { useFieldErrors } from "@/hooks/use-field-errors";
import { useFormSubmit, messageOf } from "@/hooks/use-form-submit";
import { useLeaveConfirm } from "@/hooks/use-leave-guard";
import { testConnection, type ConnectionRow } from "@/lib/api/connections";
import { connectionTypesQueryOptions } from "@/lib/queries/connection-types";
import { useCreateConnection } from "@/lib/queries/connections";

import { ConnectionFields } from "./fields";
import {
  connectConfigFromDraft,
  createFromDraft,
  createRequestGuard,
  emptyConnectionDraft,
  isCollectionField,
  resetDraftForType,
  resetDraftForDirection,
  validateConnectionDraft,
  type ConnectionDraft,
} from "./form";

type TestState = { ok: boolean; message: string } | null;

/** {@link ConnectionCreateSheet} 의 props. */
export interface ConnectionCreateSheetProps {
  open: boolean;
  /** Job의 Source/Destination에서 진입한 경우 용도를 고정한다. */
  fixedDirection?: "source" | "destination";
  onClose: () => void;
  /**
   * 생성 성공 콜백. 인자는 생성된 행.
   *
   * @remarks
   * 목록 갱신은 mutation 의 무효화가 처리하므로, 생성된 행이 따로 필요할 때만 전달.
   */
  onSaved?: (saved: ConnectionRow) => void;
}

/**
 * Connection 생성 드로어.
 *
 * @remarks
 * 등록한 Connection 은 고치지 않는다. 접속 정보가 바뀌면 지우고 다시 만든다 — 이미
 * 그 Connection 으로 수집한 Job 이 있는데 붙을 곳만 갈아 끼우면 계보가 어긋난다.
 */
export function ConnectionCreateSheet({
  open,
  onClose,
  onSaved,
  fixedDirection,
}: ConnectionCreateSheetProps) {
  const [saved, setSaved] = useState(false);
  const askLeave = useLeaveConfirm();
  const [draft, setDraft] = useState<ConnectionDraft>(() => emptyConnectionDraft(fixedDirection));
  const dirty = JSON.stringify(draft) !== JSON.stringify(emptyConnectionDraft(fixedDirection));
  const [testing, setTesting] = useState(false);
  const [testState, setTestState] = useState<TestState>(null);
  const [showPassword, setShowPassword] = useState(false);
  const { data: types = [] } = useQuery(connectionTypesQueryOptions);
  const testGuard = useRef(createRequestGuard());
  const create = useCreateConnection();

  const { errors, validate, setErrors, clearField, clearAll, setFieldError } =
    useFieldErrors<ConnectionDraft>(validateConnectionDraft);

  const {
    submitting: busy,
    error,
    handleSubmit,
    clearError,
  } = useFormSubmit(async () => {
    const valid = validate(draft);
    if (!valid || testing || saved) return;

    const created = await create.mutateAsync(createFromDraft(valid));

    setSaved(true);
    onSaved?.(created);
    onClose();
  });

  useEffect(() => {
    testGuard.current.invalidate();
    if (!open) return;
    setDraft(emptyConnectionDraft(fixedDirection));
    clearAll();
    clearError();
    setTestState(null);
    setSaved(false);
    setShowPassword(false);
    setTesting(false);
  }, [open, fixedDirection, clearAll, clearError]);

  useEffect(() => {
    const guard = testGuard.current;
    return () => guard.invalidate();
  }, []);

  function setField<K extends keyof ConnectionDraft>(key: K, value: ConnectionDraft[K]) {
    setDraft((current) =>
      key === "direction_type"
        ? resetDraftForDirection(current, String(value))
        : { ...current, [key]: value },
    );
    if (key === "direction_type") clearAll();
    else clearField(key);
    clearError();

    // 수집 범위는 접속에 영향이 없다. 여기서 시험 결과를 버리면 그 값을 넣으려고 연
    // 수집 정보 절이 입력하는 순간 닫힌다.
    if (isCollectionField(draft.connection_type, String(key))) return;

    resetTest();
  }

  function resetTest() {
    setTestState(null);
    testGuard.current.invalidate();
    setTesting(false);
  }

  async function runTest() {
    // 수집 범위는 연결된 뒤에 정한다. 아직 못 넣은 값을 시험 전에 요구하지 않는다.
    const found = validateConnectionDraft(draft, { skipCollection: true });
    setErrors(found);
    if (Object.keys(found).length > 0) return;

    setTesting(true);
    clearError();
    setTestState(null);
    const requestGeneration = testGuard.current.begin();
    try {
      const result = await testConnection({
        connection_type: draft.connection_type,
        direction_type: draft.direction_type,
        config: connectConfigFromDraft(draft),
        secret: draft.password,
      });
      if (testGuard.current.isCurrent(requestGeneration)) {
        // `code` 는 ok · unreachable · timeout · auth_failed · path_not_found 등.
        // `detail` 이 있으면 그것이 사람에게 더 쓸모 있다.
        setTestState({ ok: result.connected, message: result.detail ?? result.code });
      }
    } catch (cause) {
      if (testGuard.current.isCurrent(requestGeneration)) {
        setTestState({ ok: false, message: messageOf(cause) });
      }
    } finally {
      if (testGuard.current.isCurrent(requestGeneration)) setTesting(false);
    }
  }

  async function closeSheet() {
    if (busy || !(await askLeave(dirty))) return;
    testGuard.current.invalidate();
    onClose();
  }

  return (
    <DetailPageContainer
      open={open}
      onClose={() => void closeSheet()}
      busy={busy}
      closeOnBackdropClick={false}
      onSubmit={handleSubmit}
      // 접속·수집 입력이 함께 들어와 기본 폭에서는 한 칸이 눌린다.
      size="wide"
      title="Connection 생성"
      description="Connection 용도와 접속 정보를 입력해 주세요."
      footer={
        <>
          <Button type="submit" disabled={busy || testing}>
            {busy ? "저장 중…" : "Connection 생성"}
          </Button>
          <Button type="button" variant="outline" disabled={busy} onClick={() => void closeSheet()}>
            취소
          </Button>
        </>
      }
    >
      <fieldset disabled={busy} className="space-y-5">
        <ConnectionFields
          draft={draft}
          errors={errors}
          directionLocked={fixedDirection !== undefined}
          showPassword={showPassword}
          types={types}
          collectionUnlocked={testState?.ok === true}
          testSection={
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
          }
          onFieldChange={setField}
          onTypeChange={(type) => {
            setDraft((current) => resetDraftForType(current, type));
            clearAll();
            clearError();
            resetTest();
          }}
          onTogglePassword={() => setShowPassword((shown) => !shown)}
        />
      </fieldset>
    </DetailPageContainer>
  );
}
