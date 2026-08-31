import type { ReactNode } from "react";

import { PageHeader, type PageCrumb } from "@/components/ardp/page-header";

/** {@link ListPageContainer} 의 props. */
export interface ListPageContainerProps {
  /** 페이지 제목. 헤더의 `h1` 으로 렌더링. */
  title: string;
  /** 제목 아래 보조 설명. */
  description?: ReactNode;
  /** 브레드크럼 경로. 마지막 항목이 현재 페이지. */
  path?: PageCrumb[];
  /** 헤더 우측 영역. 주로 등록 버튼 배치. */
  actions?: ReactNode;
  /** 헤더 아래 본문. */
  children: ReactNode;
}

/**
 * 목록 페이지 공통 레이아웃. 헤더(브레드크럼·제목·설명·액션)와 본문 배치.
 *
 * @remarks
 * 최상위가 Fragment 인 이유는 상위 레이아웃의 `space-y-5` 가 직계 자식에만 적용되기 때문.
 * `div` 로 감싸면 헤더와 본문이 한 덩어리가 되어 사이 간격 소실.
 *
 * 목록이 아닌 페이지(대시보드·마법사)는 {@link PageHeader} 직접 사용.
 *
 * @example
 * ```tsx
 * <ListPageContainer
 *   title="Connection 목록"
 *   description="고객 원천을 등록하고 관리한다."
 *   path={[{ label: "Connection" }, { label: "Connection 목록" }]}
 * >
 *   <ConnectionTable />
 * </ListPageContainer>
 * ```
 */
export function ListPageContainer({
  title,
  description,
  path,
  actions,
  children,
}: ListPageContainerProps) {
  return (
    <>
      <PageHeader title={title} description={description} path={path} actions={actions} />
      {children}
    </>
  );
}
