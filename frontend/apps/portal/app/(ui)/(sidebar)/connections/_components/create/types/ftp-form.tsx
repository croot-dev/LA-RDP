"use client";

import { Field } from "@/components/ardp/field";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";

import { ConnectSection, CredentialFields, HostPortFields, type TypeFieldsProps } from "./fields";

/**
 * FTP 접속 정보.
 *
 * @remarks
 * 시작 경로는 붙을 대상이라 여기서 받는다. 그래서 FTP 에는 따로 받을 수집 범위가 없다.
 */
export function FtpConnectFields(props: TypeFieldsProps) {
  const { draft, errors, onFieldChange } = props;

  return (
    <ConnectSection>
      <HostPortFields
        draft={draft}
        errors={errors}
        placeholder="files.example.com"
        onFieldChange={onFieldChange}
      />

      <Field id="connection-path" label="시작 경로" error={errors.path} required>
        <Input
          id="connection-path"
          value={draft.path}
          onChange={(event) => onFieldChange("path", event.target.value)}
          placeholder="예: /incoming/data"
          aria-invalid={Boolean(errors.path)}
          aria-required="true"
          aria-describedby={errors.path ? "connection-path-error" : undefined}
        />
      </Field>

      <CredentialFields {...props} placeholder="ardp_reader" />

      <label htmlFor="connection-passive" className="flex cursor-pointer items-center gap-2">
        <Checkbox
          id="connection-passive"
          checked={draft.passive}
          onCheckedChange={(checked) => onFieldChange("passive", checked === true)}
        />
        Passive 모드 사용
      </label>
    </ConnectSection>
  );
}
