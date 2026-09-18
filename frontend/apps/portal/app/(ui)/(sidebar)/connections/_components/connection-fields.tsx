"use client";

import { Eye, EyeOff } from "lucide-react";

import { Field, ReadField } from "@/components/ardp/field";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { ConnectionType, ConnectionTypeInfo } from "@/lib/api/connections";

import { ConnectionDirectionField, ConnectionDirectionLabel } from "./connection-direction";
import {
  DESTINATION_CONNECTION_TYPES,
  type ConnectionDraft,
  type ConnectionDraftErrors,
} from "./connection-form";

interface ConnectionFieldsProps {
  draft: ConnectionDraft;
  errors: ConnectionDraftErrors;
  editing: boolean;
  directionLocked?: boolean;
  showPassword: boolean;
  types: ConnectionTypeInfo[];
  onFieldChange: <K extends keyof ConnectionDraft>(key: K, value: ConnectionDraft[K]) => void;
  onTypeChange: (type: ConnectionType) => void;
  onTogglePassword: () => void;
}

export function ConnectionFields({
  draft,
  errors,
  editing,
  directionLocked = false,
  showPassword,
  types,
  onFieldChange,
  onTypeChange,
  onTogglePassword,
}: ConnectionFieldsProps) {
  const isFtp = draft.connection_type === "ftp";
  const typeLabel =
    types.find((info) => info.connection_type === draft.connection_type)?.label ??
    draft.connection_type;
  const availableTypes = types.filter(
    (info) =>
      draft.direction_type !== "destination" ||
      DESTINATION_CONNECTION_TYPES.includes(info.connection_type),
  );

  return (
    <>
      <section className="space-y-4">
        <h3 className="font-semibold">기본 정보</h3>
        <Field id="connection-name" label="Connection 명" error={errors.name} required>
          <Input
            id="connection-name"
            value={draft.name}
            onChange={(event) => onFieldChange("name", event.target.value)}
            placeholder="예: 영업 실적 DW"
            aria-invalid={Boolean(errors.name)}
            aria-required="true"
            aria-describedby={errors.name ? "connection-name-error" : undefined}
          />
        </Field>

        {editing ? (
          <LockedIdentity direction={draft.direction_type} typeLabel={typeLabel} />
        ) : (
          <>
            <ConnectionDirectionField
              value={draft.direction_type}
              onChange={(value) => onFieldChange("direction_type", value)}
              readOnly={directionLocked}
              error={errors.direction_type}
            />

            <Field
              id="connection-type"
              label="Connection 유형"
              error={errors.connection_type}
              required
            >
              <Select value={draft.connection_type} onValueChange={onTypeChange}>
                <SelectTrigger id="connection-type" className="w-full" aria-required="true">
                  <SelectValue placeholder="유형 선택">{typeLabel}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  {availableTypes.map((info) => (
                    <SelectItem key={info.connection_type} value={info.connection_type}>
                      {info.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
          </>
        )}
      </section>

      <section className="space-y-4 border-t pt-5">
        <div>
          <h3 className="font-semibold">접속 정보</h3>
          <p className="text-muted-foreground mt-1 text-xs">
            {isFtp
              ? "FTP 서버 접속 정보를 입력합니다."
              : "PostgreSQL 서버와 데이터베이스 인증 정보를 입력합니다."}
          </p>
        </div>

        <div className="grid grid-cols-[1fr_7rem] gap-3">
          <Field id="connection-host" label="호스트" error={errors.host} required>
            <Input
              id="connection-host"
              value={draft.host}
              onChange={(event) => onFieldChange("host", event.target.value)}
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
              onChange={(event) => onFieldChange("port", event.target.value)}
              aria-invalid={Boolean(errors.port)}
              aria-required="true"
              aria-describedby={errors.port ? "connection-port-error" : undefined}
            />
          </Field>
        </div>

        <Field
          id="connection-path"
          label={isFtp ? "시작 경로" : "데이터베이스명"}
          error={errors.path}
          required
        >
          <Input
            id="connection-path"
            value={draft.path}
            onChange={(event) => onFieldChange("path", event.target.value)}
            placeholder={isFtp ? "예: /incoming/data" : "예: sales"}
            aria-invalid={Boolean(errors.path)}
            aria-required="true"
            aria-describedby={errors.path ? "connection-path-error" : undefined}
          />
        </Field>

        <Field id="connection-username" label="사용자명" error={errors.username} required>
          <Input
            id="connection-username"
            value={draft.username}
            onChange={(event) => onFieldChange("username", event.target.value)}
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
              onChange={(event) => onFieldChange("password", event.target.value)}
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
              onClick={onTogglePassword}
            >
              {showPassword ? <EyeOff /> : <Eye />}
            </Button>
          </div>
        </Field>

        <label htmlFor="connection-option" className="flex cursor-pointer items-center gap-2">
          <Checkbox
            id="connection-option"
            checked={isFtp ? draft.passive : draft.ssl}
            onCheckedChange={(checked) =>
              onFieldChange(isFtp ? "passive" : "ssl", checked === true)
            }
          />
          {isFtp ? "Passive 모드 사용" : "SSL 연결 사용"}
        </label>
      </section>
    </>
  );
}

/**
 * 수정 화면에서 잠기는 용도·유형.
 *
 * @remarks
 * 둘 다 등록 후 못 바꾸므로 한 벌로 묶는다. 한쪽만 `disabled` 된 입력으로 두면 모양이
 * 갈리고, 눌러 볼 수 있을 것처럼 보인다.
 */
function LockedIdentity({ direction, typeLabel }: { direction: string; typeLabel: string }) {
  return (
    <div className="bg-muted/40 rounded-md border p-3">
      {/* 좁으면 라벨·값 두 칸으로 접힌다. 네 칸을 유지하면 값이 눌린다. */}
      <dl className="grid grid-cols-[auto_minmax(0,1fr)] items-center gap-x-3 gap-y-2 text-sm sm:grid-cols-[auto_minmax(0,1fr)_auto_minmax(0,1fr)] sm:gap-x-6">
        <ReadField label="용도">
          <ConnectionDirectionLabel value={direction} />
        </ReadField>
        <ReadField label="유형">{typeLabel}</ReadField>
      </dl>
    </div>
  );
}
