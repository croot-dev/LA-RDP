"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Eye, EyeOff, LoaderCircle, Plus, XCircle } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useToast } from "@/components/ardp/toast-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { messageOf } from "@/hooks/use-form-submit";
import { testConnection, type ConnectionRow, type ConnectionType } from "@/lib/api/connections";
import { createJob, type JobCreate } from "@/lib/api/jobs";
import { connectionUriOf } from "@/lib/connection-uri";
import { connectionTypesQueryOptions } from "@/lib/queries/connection-types";
import { connectionsQueryOptions } from "@/lib/queries/connections";
import { useStartJob } from "@/lib/queries/jobs";
import { cn } from "@/lib/utils";

import {
  configFromDraft,
  draftFromRow,
  emptyConnectionDraft,
  resetDraftForType,
  validateConnectionDraft,
  type ConnectionDraft,
  type ConnectionDraftErrors,
} from "../../../connections/_components/connection-form";
import { badgeOf } from "../../../connections/_components/connection-ui";
import type { JobSourceSelection } from "./job-source-selection";

type TestState = { ok: boolean; message: string } | null;

export function DestinationStep({
  sourceSelection,
  onBack,
}: {
  sourceSelection: JobSourceSelection;
  onBack: () => void;
}) {
  const { toast } = useToast();
  const router = useRouter();
  const [draft, setDraft] = useState<ConnectionDraft>(emptyConnectionDraft);
  const [errors, setErrors] = useState<ConnectionDraftErrors>({});
  const [showPassword, setShowPassword] = useState(false);
  const [picking, setPicking] = useState(false);
  const [testing, setTesting] = useState(false);
  const [registering, setRegistering] = useState(false);
  const [createdJobId, setCreatedJobId] = useState<number | null>(null);
  const [created, setCreated] = useState(false);
  const start = useStartJob();
  const [testState, setTestState] = useState<TestState>(null);
  const { data: types = [] } = useQuery(connectionTypesQueryOptions);
  const { data: connectionPage, isPending: loadingConnections } = useQuery({
    ...connectionsQueryOptions({ size: 100 }),
    enabled: picking,
  });

  /** 유형의 표시 이름. 목록에 없는 유형은 코드를 그대로 표시. */
  function labelOfType(type: ConnectionType) {
    return types.find((info) => info.connection_type === type)?.label ?? type;
  }

  function change<K extends keyof ConnectionDraft>(key: K, value: ConnectionDraft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined }));
    setTestState(null);
  }

  function changeType(type: ConnectionType) {
    setDraft((current) => resetDraftForType(current, type));
    setErrors({});
    setTestState(null);
  }

  function pick(row: ConnectionRow) {
    setDraft(draftFromRow(row));
    setErrors({});
    setTestState(null);
    setPicking(false);
  }

  async function runTest() {
    const found = validateDestinationDraft(draft);
    setErrors(found);
    if (Object.keys(found).length > 0) return;

    setTesting(true);
    setTestState(null);
    try {
      const result = await testConnection({
        connection_type: draft.connection_type,
        config: configFromDraft(draft),
        secret: draft.password,
      });
      setTestState({
        ok: result.connected,
        message: result.detail ?? result.code,
      });
    } catch (cause) {
      setTestState({ ok: false, message: messageOf(cause) });
    } finally {
      setTesting(false);
    }
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (registering || (created && createdJobId === null)) return;
    const found = validateDestinationDraft(draft);
    setErrors(found);
    if (!created && (Object.keys(found).length > 0 || !testState?.ok)) return;

    const payload: JobCreate = {
      job_name: sourceSelection.jobName,
      scan_ids: sourceSelection.scanIds,
      destination: {
        connection_type: draft.connection_type,
        config: configFromDraft(draft),
        secret: draft.password,
      },
    };
    setRegistering(true);
    let jobId = createdJobId;
    let creationSucceeded = created;
    try {
      if (jobId === null) {
        jobId = await createJob(payload);
        creationSucceeded = true;
        setCreated(true);
        setCreatedJobId(jobId);
      }
      // 시작 실패 시 같은 Job으로 재시도하여 중복 생성 방지.
      await start.mutateAsync(jobId);
      toast({
        type: "success",
        title: "Job을 시작했습니다.",
        description: `Job #${jobId}`,
      });
      // 이동 중에도 버튼은 잠근 채로 둔다. 여기서 풀면 등록이 두 번 눌린다.
      router.push("/jobs");
    } catch (cause) {
      setRegistering(false);
      toast({
        type: "error",
        title: creationSucceeded
          ? "Job은 생성됐지만 시작하지 못했습니다."
          : "Job 등록에 실패했습니다.",
        description: messageOf(cause),
      });
    }
  }

  return (
    <form className="space-y-6" onSubmit={(event) => void submit(event)}>
      <fieldset disabled={registering || created}>
        <Card>
          <CardContent className="divide-y p-0">
            <section className="flex flex-col gap-4 p-6 sm:flex-row sm:items-start sm:justify-between">
              <div>
                <CardTitle>Destination 설정</CardTitle>
                <p className="text-muted-foreground mt-1 text-sm">
                  저장 위치의 접속 정보를 입력하거나 기존 Connection을 불러오세요.
                </p>
              </div>
              <Button type="button" variant="outline" onClick={() => setPicking(true)}>
                <Plus /> Connection 불러오기
              </Button>
            </section>

            <section className="space-y-5 p-6">
              <div>
                <h3 className="font-semibold">기본 및 접속 정보</h3>
                <p className="text-muted-foreground mt-1 text-xs">
                  산출물을 저장할 Destination과 인증 정보를 설정합니다.
                </p>
              </div>
              <div className="grid gap-4 md:grid-cols-[18rem_1fr]">
                <Field id="destination-type" label="Destination 유형" required>
                  <Select value={draft.connection_type} onValueChange={changeType}>
                    <SelectTrigger id="destination-type" className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {types.map((type) => (
                        <SelectItem key={type.connection_type} value={type.connection_type}>
                          {type.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </Field>
              </div>

              <div className="grid gap-4 md:grid-cols-[1fr_9rem]">
                <Field id="destination-host" label="Host" error={errors.host} required>
                  <Input
                    id="destination-host"
                    value={draft.host}
                    onChange={(event) => change("host", event.target.value)}
                    placeholder="server.company.internal"
                  />
                </Field>
                <Field id="destination-port" label="Port" error={errors.port} required>
                  <Input
                    id="destination-port"
                    type="number"
                    min={1}
                    max={65535}
                    value={draft.port}
                    onChange={(event) => change("port", event.target.value)}
                  />
                </Field>
              </div>

              <Field
                id="destination-path"
                label={draft.connection_type === "postgres" ? "데이터베이스" : "저장 경로"}
                error={errors.path}
                required
              >
                <Input
                  id="destination-path"
                  value={draft.path}
                  onChange={(event) => change("path", event.target.value)}
                  placeholder={
                    draft.connection_type === "postgres" ? "예: analytics" : "예: /ardp/output"
                  }
                />
              </Field>

              <div className="grid gap-4 md:grid-cols-2">
                <Field id="destination-user" label="사용자 ID" error={errors.username} required>
                  <Input
                    id="destination-user"
                    value={draft.username}
                    onChange={(event) => change("username", event.target.value)}
                    placeholder="ardp_writer"
                  />
                </Field>
                <Field id="destination-password" label="비밀번호" error={errors.password} required>
                  <div className="relative">
                    <Input
                      id="destination-password"
                      type={showPassword ? "text" : "password"}
                      value={draft.password}
                      onChange={(event) => change("password", event.target.value)}
                      className="pr-10"
                      placeholder="연결 테스트에 사용할 비밀번호"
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
              </div>
            </section>

            <section className="space-y-3 p-6">
              <div>
                <h3 className="font-semibold">연결 테스트</h3>
                <p className="text-muted-foreground mt-1 text-xs">
                  현재 정보로 Destination 접근 및 쓰기 권한을 확인합니다.
                </p>
              </div>
              <div className="flex flex-col gap-3 sm:flex-row">
                <Button
                  type="button"
                  variant="outline"
                  disabled={testing}
                  onClick={() => void runTest()}
                >
                  {testing ? <LoaderCircle className="animate-spin" /> : null}
                  {testing ? "확인 중" : "연결 테스트"}
                </Button>
                {testState ? (
                  <div
                    role="status"
                    className={cn(
                      "flex flex-1 items-center gap-2 rounded-md border px-4 py-2 text-sm",
                      testState.ok
                        ? "border-status-success-border bg-status-success-subtle text-status-success"
                        : "border-status-error-border bg-status-error-subtle text-status-error",
                    )}
                  >
                    {testState.ok ? <CheckCircle2 /> : <XCircle />}
                    <span>{testState.message}</span>
                  </div>
                ) : null}
              </div>
              <p className="text-muted-foreground text-xs">
                Connection을 다시 불러오거나 입력값을 수정하면 테스트 결과가 초기화됩니다.
              </p>
            </section>

            <section className="p-6">
              <CardTitle>패키징 옵션</CardTitle>
              <p className="text-muted-foreground mt-1 text-xs">
                기본값이 적용되며 변경할 수 없습니다.
              </p>
              <div className="mt-5 grid gap-5 sm:grid-cols-2">
                <ReadonlyOption
                  checked={false}
                  label="원본파일 포함"
                  description="수집 원본을 산출물에 포함"
                />
                <ReadonlyOption checked label="압축" description="산출물을 tar 패키지로 압축" />
              </div>
            </section>
          </CardContent>
        </Card>
      </fieldset>

      <div className="flex justify-end gap-3">
        <Button type="button" variant="outline" onClick={onBack} disabled={registering || created}>
          이전
        </Button>
        <Button
          type="submit"
          disabled={registering || (created ? createdJobId === null : !testState?.ok)}
        >
          {registering
            ? created
              ? "시작 중"
              : "등록 중"
            : createdJobId !== null
              ? "시작 재시도"
              : "등록"}
        </Button>
      </div>

      <Dialog open={picking} onOpenChange={setPicking}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Connection 불러오기</DialogTitle>
            <DialogDescription>Destination으로 사용할 Connection을 선택하세요.</DialogDescription>
          </DialogHeader>
          <div className="max-h-80 space-y-2 overflow-y-auto">
            {loadingConnections ? (
              <div className="text-muted-foreground flex items-center justify-center gap-2 py-10 text-sm">
                <LoaderCircle className="animate-spin" /> 불러오는 중
              </div>
            ) : connectionPage?.items.length ? (
              connectionPage.items.map((row) => (
                <button
                  key={row.connection_id}
                  type="button"
                  className="hover:bg-muted focus-visible:ring-ring w-full rounded-md border p-4 text-left focus-visible:outline-none focus-visible:ring-2"
                  onClick={() => pick(row)}
                >
                  <span className="flex items-center gap-2">
                    <span className="truncate font-medium">{row.name}</span>
                    <Badge
                      variant="outline"
                      className={cn("shrink-0 px-2 py-0.5 text-xs", badgeOf(row.connection_type))}
                    >
                      {labelOfType(row.connection_type)}
                    </Badge>
                  </span>
                  <span className="text-muted-foreground mt-1 block truncate font-mono text-xs">
                    {connectionUriOf(row)}
                  </span>
                </button>
              ))
            ) : (
              <p className="text-muted-foreground py-10 text-center text-sm">
                등록된 Connection이 없습니다.
              </p>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </form>
  );
}

function ReadonlyOption({
  checked,
  label,
  description,
}: {
  checked: boolean;
  label: string;
  description: string;
}) {
  return (
    <div className="flex items-center gap-3" aria-disabled="true">
      <span
        role="switch"
        aria-checked={checked}
        aria-readonly="true"
        className={cn(
          "relative h-6 w-11 shrink-0 rounded-full",
          checked ? "bg-primary" : "bg-muted",
        )}
      >
        <span
          className={cn(
            "bg-card absolute top-1 size-4 rounded-full shadow-sm",
            checked ? "left-6" : "left-1",
          )}
        />
      </span>
      <span>
        <span className="block text-sm font-medium">{label}</span>
        <span className="text-muted-foreground block text-xs">{description}</span>
      </span>
    </div>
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
      {error ? <p className="text-destructive text-xs">{error}</p> : null}
    </div>
  );
}

/** 공용 Connection 검증에서 Destination에 존재하지 않는 이름 필드만 제외한다. */
function validateDestinationDraft(draft: ConnectionDraft): ConnectionDraftErrors {
  const errors = validateConnectionDraft(draft, { passwordRequired: true });
  delete errors.name;
  return errors;
}
