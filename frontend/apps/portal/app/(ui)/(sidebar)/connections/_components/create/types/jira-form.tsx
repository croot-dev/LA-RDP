"use client";

import { useQuery } from "@tanstack/react-query";

import { Field } from "@/components/ardp/field";
import { MultiSelect } from "@/components/ardp/multi-select";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { listConnectionOptions } from "@/lib/api/connections";

import {
  optionConfigFromDraft,
  type ConnectionDraft,
  type ConnectionDraftErrors,
} from "../form";
import { CollectSection, ConnectSection, CredentialFields, HostPortFields } from "./fields";
import type { TypeFieldsProps } from "./fields";

/** JIRA 접속 정보. 프로젝트는 붙은 뒤에 고르므로 여기서 받지 않는다. */
export function JiraConnectFields(props: TypeFieldsProps) {
  const { draft, errors, onFieldChange } = props;

  return (
    <ConnectSection>
      <HostPortFields
        draft={draft}
        errors={errors}
        placeholder="jira.company.internal"
        onFieldChange={onFieldChange}
      />

      <Field id="connection-context-path" label="Context Path" error={errors.context_path}>
        <Input
          id="connection-context-path"
          value={draft.context_path}
          onChange={(event) => onFieldChange("context_path", event.target.value)}
          placeholder="/jira"
          aria-describedby={errors.context_path ? "connection-context-path-error" : undefined}
        />
        <p className="text-muted-foreground text-xs">
          브라우저 주소가 …/jira/secure/Dashboard.jspa 면 /jira 입니다.
        </p>
      </Field>

      <CredentialFields {...props} placeholder="docbot" />

      <div className="flex flex-wrap gap-5">
        <label htmlFor="connection-ssl" className="flex cursor-pointer items-center gap-2">
          <Checkbox
            id="connection-ssl"
            checked={draft.ssl}
            onCheckedChange={(checked) => onFieldChange("ssl", checked === true)}
          />
          HTTPS 사용
        </label>
        {/* 암호화 여부가 아니라 인증서를 믿을지다. 체인이 불완전한 사내 서버는 끈다. */}
        <label htmlFor="connection-verify-ssl" className="flex cursor-pointer items-center gap-2">
          <Checkbox
            id="connection-verify-ssl"
            disabled={!draft.ssl}
            checked={draft.verify_ssl}
            onCheckedChange={(checked) => onFieldChange("verify_ssl", checked === true)}
          />
          서버 인증서 검증
        </label>
      </div>
    </ConnectSection>
  );
}

/**
 * JIRA 수집 대상.
 *
 * @remarks
 * 프로젝트와 상태는 화면이 목록을 만들 수 없다. 그 계정이 무엇을 볼 수 있는지는 원천만
 * 안다. 접속에 필요한 값이 모두 채워지면 커넥터를 통해 물어 선택지를 받는다.
 */
export function JiraCollectFields({
  draft,
  errors,
  onFieldChange,
}: {
  draft: ConnectionDraft;
  errors: ConnectionDraftErrors;
  onFieldChange: <K extends keyof ConnectionDraft>(key: K, value: ConnectionDraft[K]) => void;
}) {
  // 이 절은 연결 시험을 통과해야 그려지므로 접속 정보가 이미 차 있다. 그래도 빈 값으로
  // 원천을 부르지 않도록 확인한다.
  const canQuery = Boolean(
    draft.host.trim() && draft.username.trim() && draft.password && Number(draft.port) > 0,
  );

  const projects = useQuery({
    queryKey: ["connection-options", "jira", "project", optionConfigFromDraft(draft, "project")],
    queryFn: () =>
      listConnectionOptions("jira", "project", {
        config: optionConfigFromDraft(draft, "project"),
        secret: draft.password,
      }),
    enabled: canQuery,
    retry: false,
  });

  const statuses = useQuery({
    queryKey: ["connection-options", "jira", "statuses", optionConfigFromDraft(draft, "statuses")],
    queryFn: () =>
      listConnectionOptions("jira", "statuses", {
        config: optionConfigFromDraft(draft, "statuses"),
        secret: draft.password,
      }),
    enabled: canQuery && Boolean(draft.project),
    retry: false,
  });

  return (
    <CollectSection description="이 계정이 볼 수 있는 프로젝트와 상태입니다.">
      <Field id="connection-project" label="프로젝트" error={errors.project} required>
        {projects.isPending ? (
          <Skeleton className="h-9 w-full" />
        ) : (
          <Select
            value={draft.project}
            disabled={projects.isError || projects.data?.length === 0}
            onValueChange={(project) => {
              onFieldChange("project", project);
              // 프로젝트마다 쓰는 상태가 다르다. 앞서 고른 상태는 새 프로젝트에 없을 수 있다.
              onFieldChange("statuses", []);
            }}
          >
            <SelectTrigger id="connection-project" className="w-full" aria-required="true">
              <SelectValue placeholder="프로젝트 선택" />
            </SelectTrigger>
            <SelectContent>
              {(projects.data ?? []).map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label} ({option.value})
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
      </Field>
      {projects.isError ? (
        <p role="alert" className="text-destructive text-sm">
          {projects.error.message}
        </p>
      ) : null}
      {projects.isSuccess && projects.data.length === 0 ? (
        <p className="text-muted-foreground text-sm">이 계정이 볼 수 있는 프로젝트가 없습니다.</p>
      ) : null}

      <Field id="connection-statuses" label="상태" error={errors.statuses}>
        {!draft.project ? (
          <p className="text-muted-foreground text-sm">프로젝트를 먼저 선택해 주세요.</p>
        ) : statuses.isPending ? (
          <Skeleton className="h-9 w-full" />
        ) : statuses.isError ? (
          <p role="alert" className="text-destructive text-sm">
            {statuses.error.message}
          </p>
        ) : (
          <MultiSelect
            options={statuses.data}
            value={draft.statuses}
            onValueChange={(next) => onFieldChange("statuses", next)}
            getOptionValue={(option) => option.value}
            getOptionLabel={(option) => option.label}
            // 고르지 않으면 모든 상태다. 빈 선택이 곧 그 뜻이라 안내를 자리표시자로 둔다.
            placeholder="모든 상태"
            searchPlaceholder="상태 검색"
            emptyMessage="이 프로젝트에 쓰이는 상태가 없습니다."
            maxVisibleTags={4}
            disabled={statuses.data.length === 0}
          />
        )}
      </Field>
    </CollectSection>
  );
}
