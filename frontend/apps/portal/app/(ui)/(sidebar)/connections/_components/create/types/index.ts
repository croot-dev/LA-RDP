import type { ComponentType } from "react";

import type { ConnectionDraft, ConnectionDraftErrors } from "../form";
import type { TypeFieldsProps } from "./fields";
import { FtpConnectFields } from "./ftp-form";
import { JiraCollectFields, JiraConnectFields } from "./jira-form";
import { PostgresCollectFields, PostgresConnectFields } from "./postgres-form";

/** 수집 범위 폼이 받는 값. 접속 정보와 달리 비밀번호 표시를 다루지 않는다. */
export interface CollectFieldsProps {
  draft: ConnectionDraft;
  errors: ConnectionDraftErrors;
  onFieldChange: <K extends keyof ConnectionDraft>(key: K, value: ConnectionDraft[K]) => void;
}

/**
 * 유형별 폼 한 벌.
 *
 * @remarks
 * `collect` 가 없는 유형은 접속 정보만으로 끝난다. FTP 의 시작 경로처럼 붙을 대상이
 * 곧 수집 범위인 경우다.
 */
export interface ConnectionTypeForm {
  connect: ComponentType<TypeFieldsProps>;
  collect?: ComponentType<CollectFieldsProps>;
}

/**
 * 유형별 입력 폼.
 *
 * @remarks
 * 서버가 `/connection-types` 로 알려 주는 유형 중 화면이 폼을 가진 것만 담는다. 모르는
 * 유형이 오면 {@link formForType} 이 `undefined` 를 준다.
 */
const TYPE_FORMS: Readonly<Record<string, ConnectionTypeForm>> = {
  postgres: { connect: PostgresConnectFields, collect: PostgresCollectFields },
  ftp: { connect: FtpConnectFields },
  jira: { connect: JiraConnectFields, collect: JiraCollectFields },
};

export function formForType(connectionType: string): ConnectionTypeForm | undefined {
  return TYPE_FORMS[connectionType];
}
