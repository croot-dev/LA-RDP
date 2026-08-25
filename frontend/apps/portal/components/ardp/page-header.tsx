import Link from "next/link";
import { Fragment, type ReactNode } from "react";

import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { typography } from "@/lib/ui-presets";
import { cn } from "@/lib/utils";

export type PageCrumb = {
  label: string;
  /** 없으면 링크 없이 글자만 그린다. */
  href?: string;
};

/** 목록·상세 화면의 제목 줄. 경로 · 제목 · 설명 · 우측 동작을 같은 모양으로 놓는다. */
export function PageHeader({
  title,
  description,
  path,
  actions,
  className,
}: {
  title: string;
  description?: ReactNode;
  path?: PageCrumb[];
  actions?: ReactNode;
  className?: string;
}) {
  return (
    <header className={cn("space-y-2", className)}>
      {path && path.length > 0 ? (
        <Breadcrumb>
          <BreadcrumbList>
            {path.map((crumb, index) => {
              const last = index === path.length - 1;
              return (
                <Fragment key={`${crumb.label}-${index}`}>
                  <BreadcrumbItem>
                    {last ? (
                      <BreadcrumbPage>{crumb.label}</BreadcrumbPage>
                    ) : crumb.href ? (
                      <BreadcrumbLink asChild>
                        <Link href={crumb.href}>{crumb.label}</Link>
                      </BreadcrumbLink>
                    ) : (
                      // BreadcrumbPage 로 그리면 aria-current="page" 가 중간 조각에도 붙는다.
                      <span>{crumb.label}</span>
                    )}
                  </BreadcrumbItem>
                  {last ? null : <BreadcrumbSeparator />}
                </Fragment>
              );
            })}
          </BreadcrumbList>
        </Breadcrumb>
      ) : null}

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className={typography.pageTitle}>{title}</h1>
          {description ? (
            <p className={cn(typography.body, "text-muted-foreground")}>{description}</p>
          ) : null}
        </div>
        {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
      </div>
    </header>
  );
}
