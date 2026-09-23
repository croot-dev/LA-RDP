"use client";

import { Field } from "@/components/ardp/field";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";

import type { ConnectionDraft, ConnectionDraftErrors } from "../form";
import {
  CollectSection,
  ConnectSection,
  CredentialFields,
  HostPortFields,
  type TypeFieldsProps,
} from "./fields";

/** PostgreSQL 접속 정보. 데이터베이스명은 붙을 대상이라 여기서 받는다. */
export function PostgresConnectFields(props: TypeFieldsProps) {
  const { draft, errors, onFieldChange } = props;

  return (
    <ConnectSection>
      <HostPortFields
        draft={draft}
        errors={errors}
        placeholder="db.example.com"
        onFieldChange={onFieldChange}
      />

      <Field id="connection-path" label="데이터베이스명" error={errors.path} required>
        <Input
          id="connection-path"
          value={draft.path}
          onChange={(event) => onFieldChange("path", event.target.value)}
          placeholder="예: sales"
          aria-invalid={Boolean(errors.path)}
          aria-required="true"
          aria-describedby={errors.path ? "connection-path-error" : undefined}
        />
      </Field>

      <CredentialFields {...props} placeholder="ardp_reader" />

      <label htmlFor="connection-ssl" className="flex cursor-pointer items-center gap-2">
        <Checkbox
          id="connection-ssl"
          checked={draft.ssl}
          onCheckedChange={(checked) => onFieldChange("ssl", checked === true)}
        />
        SSL 연결 사용
      </label>
    </ConnectSection>
  );
}

/** PostgreSQL 수집 범위. 어느 스키마의 테이블을 읽을지. */
export function PostgresCollectFields({
  draft,
  errors,
  onFieldChange,
}: {
  draft: ConnectionDraft;
  errors: ConnectionDraftErrors;
  onFieldChange: <K extends keyof ConnectionDraft>(key: K, value: ConnectionDraft[K]) => void;
}) {
  return (
    <CollectSection description="수집 대상 테이블이 속한 스키마입니다.">
      <Field id="connection-schema-name" label="Schema Name" error={errors.schema_name} required>
        <Input
          id="connection-schema-name"
          value={draft.schema_name}
          onChange={(event) => onFieldChange("schema_name", event.target.value)}
          placeholder="예: sales"
          minLength={1}
          aria-invalid={Boolean(errors.schema_name)}
          aria-required="true"
          aria-describedby={errors.schema_name ? "connection-schema-name-error" : undefined}
        />
      </Field>
    </CollectSection>
  );
}
