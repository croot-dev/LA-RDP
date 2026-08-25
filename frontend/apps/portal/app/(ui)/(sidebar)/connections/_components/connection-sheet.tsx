"use client";

import { CheckCircle2, Eye, EyeOff, LoaderCircle, XCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { DetailPageContainer } from "@/components/ardp/detail-page-container";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  createConnection,
  testConnection,
  updateConnection,
  type ConnectionRow,
  type ConnectionType,
} from "@/lib/api/connections";

import {
  createRequestGuard,
  draftFromRow,
  emptyConnectionDraft,
  inputFromDraft,
  resetDraftForType,
  validateConnectionDraft,
  type ConnectionDraft,
  type ConnectionDraftErrors,
} from "./connection-form";

type TestState = { ok: boolean; message: string } | null;

export function ConnectionSheet({
  open,
  row,
  onClose,
  onSaved,
}: {
  open: boolean;
  row: ConnectionRow | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const editing = row !== null;
  const [draft, setDraft] = useState<ConnectionDraft>(emptyConnectionDraft);
  const [errors, setErrors] = useState<ConnectionDraftErrors>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testState, setTestState] = useState<TestState>(null);
  const [showPassword, setShowPassword] = useState(false);
  const testGuard = useRef(createRequestGuard());
  const sessionGuard = useRef(createRequestGuard());

  useEffect(() => {
    testGuard.current.invalidate();
    sessionGuard.current.invalidate();
    if (!open) return;
    setDraft(row ? draftFromRow(row) : emptyConnectionDraft());
    setErrors({});
    setError("");
    setTestState(null);
    setShowPassword(false);
    setTesting(false);
    setBusy(false);
  }, [open, row]);

  function setField<K extends keyof ConnectionDraft>(key: K, value: ConnectionDraft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined }));
    setTestState(null);
    setError("");
    testGuard.current.invalidate();
    setTesting(false);
  }

  function validInput() {
    const found = validateConnectionDraft(draft, { passwordRequired: !editing });
    setErrors(found);
    if (Object.keys(found).length > 0) return null;
    return inputFromDraft(draft);
  }

  async function runTest() {
    const input = validInput();
    if (!input) return;
    setTesting(true);
    setError("");
    setTestState(null);
    const requestGeneration = testGuard.current.begin();
    try {
      const result = await testConnection(input, row?.connection_id);
      if (testGuard.current.isCurrent(requestGeneration)) setTestState(result);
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

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const input = validInput();
    if (!input) return;
    setBusy(true);
    setError("");
    const requestGeneration = sessionGuard.current.begin();
    try {
      if (row) await updateConnection(row.connection_id, input);
      else await createConnection(input);
      if (sessionGuard.current.isCurrent(requestGeneration)) {
        onSaved();
        closeSheet(true);
      }
    } catch (cause) {
      if (sessionGuard.current.isCurrent(requestGeneration)) {
        setError(cause instanceof Error ? cause.message : String(cause));
      }
    } finally {
      if (sessionGuard.current.isCurrent(requestGeneration)) setBusy(false);
    }
  }

  function closeSheet(force = false) {
    if (busy && !force) return;
    testGuard.current.invalidate();
    sessionGuard.current.invalidate();
    onClose();
  }

  return (
    <DetailPageContainer
      open={open}
      onClose={() => closeSheet()}
      busy={busy}
      onSubmit={(event) => void submit(event)}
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
          <Button type="submit" disabled={busy || testing || (!editing && !testState?.ok)}>
            {busy ? "저장 중…" : editing ? "변경사항 저장" : "등록"}
          </Button>
        </>
      }
    >
      <section className="space-y-4">
        <h3 className="font-semibold">기본 정보</h3>
        <Field id="connection-name" label="Connection 명" error={errors.connection_name} required>
          <Input
            id="connection-name"
            value={draft.connection_name}
            onChange={(event) => setField("connection_name", event.target.value)}
            placeholder="예: 영업 실적 DW"
            aria-invalid={Boolean(errors.connection_name)}
            aria-required="true"
            aria-describedby={errors.connection_name ? "connection-name-error" : undefined}
          />
        </Field>

        <Field id="connection-type" label="Connection 유형" required>
          <Select
            value={draft.connection_type}
            onValueChange={(value) => {
              setDraft((current) => resetDraftForType(current, value as ConnectionType));
              setErrors({});
              setTestState(null);
              setError("");
              testGuard.current.invalidate();
              setTesting(false);
            }}
          >
            <SelectTrigger id="connection-type" className="w-full" aria-required="true">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="postgresql">DB (PostgreSQL)</SelectItem>
              <SelectItem value="ftp">FTP</SelectItem>
            </SelectContent>
          </Select>
        </Field>
      </section>

      <section className="space-y-4 border-t pt-5">
        <div>
          <h3 className="font-semibold">접속 정보</h3>
          <p className="text-muted-foreground mt-1 text-xs">
            {draft.connection_type === "postgresql"
              ? "PostgreSQL 서버와 데이터베이스 인증 정보를 입력합니다."
              : "FTP 서버 접속 정보를 입력합니다."}
          </p>
        </div>

        <div className="grid grid-cols-[1fr_7rem] gap-3">
          <Field id="connection-host" label="호스트" error={errors.host} required>
            <Input
              id="connection-host"
              value={draft.host}
              onChange={(e) => setField("host", e.target.value)}
              placeholder="db.example.com"
              aria-invalid={Boolean(errors.host)}
              aria-required="true"
              aria-describedby={errors.host ? "connection-host-error" : undefined}
            />
          </Field>
          <Field id="connection-port" label="포트" error={errors.port} required>
            <Input
              id="connection-port"
              type="number"
              min={1}
              max={65535}
              value={draft.port}
              onChange={(e) => setField("port", e.target.value)}
              aria-invalid={Boolean(errors.port)}
              aria-required="true"
              aria-describedby={errors.port ? "connection-port-error" : undefined}
            />
          </Field>
        </div>

        {draft.connection_type === "postgresql" ? (
          <Field id="connection-path" label="데이터베이스명" error={errors.default_path} required>
            <Input
              id="connection-path"
              value={draft.default_path}
              onChange={(e) => setField("default_path", e.target.value)}
              placeholder="예: sales"
              aria-invalid={Boolean(errors.default_path)}
              aria-required="true"
              aria-describedby={errors.default_path ? "connection-path-error" : undefined}
            />
          </Field>
        ) : null}

        <Field id="connection-username" label="사용자명" error={errors.username} required>
          <Input
            id="connection-username"
            value={draft.username}
            onChange={(e) => setField("username", e.target.value)}
            placeholder="ardp_reader"
            aria-invalid={Boolean(errors.username)}
            aria-required="true"
            aria-describedby={errors.username ? "connection-username-error" : undefined}
          />
        </Field>

        <Field
          id="connection-password"
          label={`비밀번호${editing ? " (변경 시에만 입력)" : ""}`}
          error={errors.password}
          required={!editing}
        >
          <div className="relative">
            <Input
              id="connection-password"
              type={showPassword ? "text" : "password"}
              value={draft.password}
              onChange={(e) => setField("password", e.target.value)}
              className="pr-10 text-xs"
              aria-invalid={Boolean(errors.password)}
              aria-required={!editing}
              aria-describedby={errors.password ? "connection-password-error" : undefined}
            />
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              className="absolute right-1 top-1/2 -translate-y-1/2"
              aria-label={showPassword ? "비밀번호 숨기기" : "비밀번호 보기"}
              onClick={() => setShowPassword((shown) => !shown)}
            >
              {showPassword ? <EyeOff /> : <Eye />}
            </Button>
          </div>
        </Field>

        <label htmlFor="connection-option" className="flex cursor-pointer items-center gap-2">
          <Checkbox
            id="connection-option"
            checked={draft.connection_type === "postgresql" ? draft.ssl : draft.passive}
            onCheckedChange={(checked) =>
              setField(draft.connection_type === "postgresql" ? "ssl" : "passive", checked === true)
            }
          />
          {draft.connection_type === "postgresql" ? "SSL 연결 사용" : "Passive 모드 사용"}
        </label>
      </section>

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

function Field({
  id,
  label,
  error,
  required,
  children,
}: {
  id: string;
  label: string;
  error?: string;
  required?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>
        {label}
        {required ? <span className="text-destructive ml-1">*</span> : null}
      </Label>
      {children}
      {error ? (
        <p id={`${id}-error`} className="text-destructive text-xs">
          {error}
        </p>
      ) : null}
    </div>
  );
}
