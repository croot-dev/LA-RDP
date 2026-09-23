"use client";

import { Eye, EyeOff } from "lucide-react";

import { Field } from "@/components/ardp/field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

import type { ConnectionDraft, ConnectionDraftErrors } from "../form";

/** 유형별 폼이 공통으로 받는 값. 각 폼이 이걸 그대로 받아 필요한 조각에 넘긴다. */
export interface TypeFieldsProps {
  draft: ConnectionDraft;
  errors: ConnectionDraftErrors;
  showPassword: boolean;
  onFieldChange: <K extends keyof ConnectionDraft>(key: K, value: ConnectionDraft[K]) => void;
  onTogglePassword: () => void;
}

/** 접속 정보 절의 제목과 테두리. 유형마다 같은 자리에 오도록 묶는다. */
export function ConnectSection({
  children,
  description,
}: {
  children: React.ReactNode;
  description?: string;
}) {
  return (
    <section className="space-y-4 border-t pt-5">
      <div>
        <h3 className="font-semibold">접속 정보</h3>
        {description ? (
          <p className="text-muted-foreground mt-1 text-xs">{description}</p>
        ) : null}
      </div>
      {children}
    </section>
  );
}

/** 수집 정보 절의 제목과 테두리. 연결이 확인된 뒤에만 그려진다. */
export function CollectSection({
  children,
  description,
}: {
  children: React.ReactNode;
  description?: string;
}) {
  return (
    <section className="space-y-4 border-t pt-5">
      <div>
        <h3 className="font-semibold">수집 정보</h3>
        {description ? (
          <p className="text-muted-foreground mt-1 text-xs">{description}</p>
        ) : null}
      </div>
      {children}
    </section>
  );
}

/** 호스트와 포트 한 줄. 포트는 좁게 고정. */
export function HostPortFields({
  draft,
  errors,
  placeholder,
  onFieldChange,
}: Pick<TypeFieldsProps, "draft" | "errors" | "onFieldChange"> & { placeholder: string }) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_7rem] gap-3">
      <Field id="connection-host" label="호스트" error={errors.host} required>
        <Input
          id="connection-host"
          value={draft.host}
          onChange={(event) => onFieldChange("host", event.target.value)}
          placeholder={placeholder}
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
          onChange={(event) => onFieldChange("port", event.target.value)}
          aria-invalid={Boolean(errors.port)}
          aria-required="true"
          aria-describedby={errors.port ? "connection-port-error" : undefined}
        />
      </Field>
    </div>
  );
}

/** 사용자명과 비밀번호 한 벌. */
export function CredentialFields({
  draft,
  errors,
  showPassword,
  placeholder,
  onFieldChange,
  onTogglePassword,
}: TypeFieldsProps & { placeholder: string }) {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Field id="connection-username" label="사용자명" error={errors.username} required>
        <Input
          id="connection-username"
          value={draft.username}
          onChange={(event) => onFieldChange("username", event.target.value)}
          placeholder={placeholder}
          aria-invalid={Boolean(errors.username)}
          aria-required="true"
          aria-describedby={errors.username ? "connection-username-error" : undefined}
        />
      </Field>

      <Field id="connection-password" label="비밀번호" error={errors.password} required>
        <div className="relative">
          <Input
            id="connection-password"
            type={showPassword ? "text" : "password"}
            autoComplete="new-password"
            value={draft.password}
            onChange={(event) => onFieldChange("password", event.target.value)}
            className="pr-10 text-xs"
            aria-invalid={Boolean(errors.password)}
            aria-required="true"
            aria-describedby={errors.password ? "connection-password-error" : undefined}
          />
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            className="absolute right-1 top-1/2 -translate-y-1/2"
            aria-label={showPassword ? "비밀번호 숨기기" : "비밀번호 보기"}
            onClick={onTogglePassword}
          >
            {showPassword ? <EyeOff /> : <Eye />}
          </Button>
        </div>
      </Field>
    </div>
  );
}
