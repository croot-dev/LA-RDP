"use client";

import type { ReactNode } from "react";

import { Field } from "@/components/ardp/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { ConnectionType, ConnectionTypeInfo } from "@/lib/api/connections";

import { ConnectionDirectionField } from "../connection-direction";
import {
  DESTINATION_CONNECTION_TYPES,
  type ConnectionDraft,
  type ConnectionDraftErrors,
} from "./form";
import { formForType } from "./types";

/** {@link ConnectionFields} 의 props. */
export interface ConnectionFieldsProps {
  draft: ConnectionDraft;
  errors: ConnectionDraftErrors;
  /** Job 에서 진입해 용도가 정해진 경우. 고른 값을 읽기 전용으로 표시 */
  directionLocked?: boolean;
  showPassword: boolean;
  types: ConnectionTypeInfo[];
  /** 연결 테스트 영역. 접속 정보와 수집 정보 사이에 배치 */
  testSection?: ReactNode;
  /**
   * 수집 정보 절 노출 여부.
   *
   * @remarks
   * 어디를 수집할지는 연결된 뒤에 정한다. 붙지도 않는 서버의 스키마명을 먼저 받으면
   * 틀린 값을 넣고도 저장 시점에야 알게 된다.
   */
  collectionUnlocked: boolean;
  onFieldChange: <K extends keyof ConnectionDraft>(key: K, value: ConnectionDraft[K]) => void;
  onTypeChange: (type: ConnectionType) => void;
  onTogglePassword: () => void;
}

/**
 * Connection 생성 폼.
 *
 * @remarks
 * 기본 정보만 직접 그리고 접속·수집은 유형별 폼에 맡긴다. 유형이 늘면
 * `connection-types/` 에 파일을 더하고 색인에 등록한다.
 */
export function ConnectionFields({
  draft,
  errors,
  directionLocked = false,
  showPassword,
  types,
  testSection,
  collectionUnlocked,
  onFieldChange,
  onTypeChange,
  onTogglePassword,
}: ConnectionFieldsProps) {
  const typeLabel =
    types.find((info) => info.connection_type === draft.connection_type)?.label ??
    draft.connection_type;
  const availableTypes = types.filter(
    (info) =>
      draft.direction_type !== "destination" ||
      DESTINATION_CONNECTION_TYPES.includes(info.connection_type),
  );
  const form = formForType(draft.connection_type);
  const ConnectFields = form?.connect;
  const CollectFields = form?.collect;

  return (
    <div className="min-w-0 space-y-5">
      <section className="space-y-4">
        <h3 className="font-semibold">기본 정보</h3>

        <ConnectionDirectionField
          value={draft.direction_type}
          onChange={(value) => onFieldChange("direction_type", value)}
          readOnly={directionLocked}
          error={errors.direction_type}
        />

        <div className="grid gap-4 pt-4 md:grid-cols-2">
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
        </div>
      </section>

      {ConnectFields ? (
        <ConnectFields
          draft={draft}
          errors={errors}
          showPassword={showPassword}
          onFieldChange={onFieldChange}
          onTogglePassword={onTogglePassword}
        />
      ) : null}

      {testSection}

      {CollectFields && collectionUnlocked ? (
        <CollectFields draft={draft} errors={errors} onFieldChange={onFieldChange} />
      ) : null}
    </div>
  );
}
