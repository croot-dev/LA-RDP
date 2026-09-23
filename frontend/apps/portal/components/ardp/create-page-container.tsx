import type { ReactNode } from "react";

import { PageHeader, type PageCrumb } from "@/components/ardp/page-header";

/** 생성 화면의 헤더, 본문 간격, 정렬과 너비를 관리한다. 폼은 본문에서 소유한다. */
export function CreatePageContainer({
  title,
  description,
  path,
  children,
}: {
  title: string;
  description?: ReactNode;
  path: PageCrumb[];
  children: ReactNode;
}) {
  return (
    <div className="min-w-0 space-y-5">
      <PageHeader title={title} description={description} path={path} />
      <div className="mx-auto w-full min-w-0 max-w-5xl">{children}</div>
    </div>
  );
}
