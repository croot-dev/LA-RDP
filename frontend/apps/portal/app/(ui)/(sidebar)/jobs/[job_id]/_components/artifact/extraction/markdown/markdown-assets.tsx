/* eslint-disable @next/next/no-img-element -- SeaweedFS 서명 URL은 Next 이미지 프록시를 거치지 않고 직접 표시한다. */
"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { defaultUrlTransform, type UrlTransform } from "react-markdown";
import { Button } from "@/components/ui/button";
import { runFileUrlQueryOptions, storageFileUrlQueryOptions } from "@/lib/queries/artifacts";
import { resolveMarkdownFile } from "./markdown-links";

interface Context {
  jobId: number;
  runId: string;
}

/** S3 이미지 주소는 서명 URL 로더에 전달하고, 다른 URL은 기본 필터로 검증한다. */
export const markdownAssetUrlTransform: UrlTransform = (url, key, node) =>
  key === "src" && node.tagName === "img" && /^s3:\/\/[^/]+\/.+/.test(url)
    ? url
    : defaultUrlTransform(url);

export function MarkdownImage({
  src,
  alt,
  title,
  ...context
}: Context & { src?: string; alt?: string; title?: string }) {
  let file;
  try {
    if (src?.startsWith("s3://")) {
      const hashIndex = src.indexOf("#");
      const storageUri = decodeURIComponent(hashIndex < 0 ? src : src.slice(0, hashIndex));
      return (
        <SignedImage
          key={storageUri}
          {...context}
          storageUri={storageUri}
          filename={storageUri}
          fragment={hashIndex < 0 ? "" : src.slice(hashIndex)}
          alt={alt}
          title={title}
        />
      );
    }
    file = resolveMarkdownFile(src ?? "");
  } catch (error) {
    return (
      <span role="status" className="text-status-error text-xs">
        {(error as Error).message}
      </span>
    );
  }
  // 외부 이미지는 Markdown 라이브러리가 검증한 주소를 그대로 사용한다.
  if (!file)
    return src ? (
      <img src={src} alt={alt ?? ""} title={title} loading="lazy" referrerPolicy="no-referrer" />
    ) : (
      <span>{alt}</span>
    );
  return (
    <SignedImage
      key={file.filename}
      {...context}
      filename={file.filename}
      fragment={file.fragment}
      alt={alt}
      title={title}
    />
  );
}

function SignedImage({
  jobId,
  runId,
  filename,
  fragment,
  alt,
  title,
  storageUri,
}: Context & {
  filename: string;
  fragment: string;
  alt?: string;
  title?: string;
  storageUri?: string;
}) {
  const container = useRef<HTMLSpanElement>(null);
  const [visible, setVisible] = useState(false);
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const renewed = useRef(false);
  const runFile = useQuery({
    ...runFileUrlQueryOptions(jobId, runId, filename),
    enabled: visible && !storageUri,
  });
  const storageFile = useQuery({
    ...storageFileUrlQueryOptions(storageUri ?? ""),
    enabled: visible && !!storageUri,
  });
  const query = storageUri ? storageFile : runFile;
  useEffect(() => {
    if (!container.current) return;
    if (typeof IntersectionObserver === "undefined") {
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { rootMargin: "200px" },
    );
    observer.observe(container.current);
    return () => observer.disconnect();
  }, []);
  const retry = () => {
    setFailedUrl(null);
    renewed.current = false;
    void query.refetch({ cancelRefetch: false });
  };
  const imageFailed = () => {
    if (query.isFetching) return;
    if (!renewed.current) {
      renewed.current = true;
      void query.refetch({ cancelRefetch: false }).then((result) => {
        if (result.data?.url === query.data?.url) setFailedUrl(query.data?.url ?? null);
      });
    } else setFailedUrl(query.data?.url ?? null);
  };
  const failed = query.isError || (!!failedUrl && failedUrl === query.data?.url);
  return (
    <span ref={container} className="inline-block max-w-full align-top">
      {failed ? (
        <span
          role="status"
          className="text-status-error inline-flex flex-wrap items-center gap-2 text-xs"
        >
          {query.error?.message ?? `${alt || filename} 이미지를 불러오지 못했습니다.`}
          <Button
            type="button"
            variant="link"
            size="xs"
            disabled={query.isFetching}
            onClick={(event) => {
              event.stopPropagation();
              retry();
            }}
          >
            다시 시도
          </Button>
        </span>
      ) : visible && query.data ? (
        <img
          src={query.data.url + fragment}
          alt={alt ?? ""}
          title={title}
          referrerPolicy="no-referrer"
          onError={imageFailed}
        />
      ) : (
        <span role="status" className="text-muted-foreground inline-block min-h-12 text-xs">
          이미지 로딩 대기 · {alt || filename}
        </span>
      )}
    </span>
  );
}

export function MarkdownLink({
  href,
  title,
  children,
  ...context
}: Context & { href?: string; title?: string; children?: ReactNode }) {
  let file;
  try {
    file = resolveMarkdownFile(href ?? "");
  } catch (error) {
    return <span title={(error as Error).message}>{children}</span>;
  }
  if (!file)
    return (
      <a href={href} title={title}>
        {children}
      </a>
    );
  return (
    <SignedFileLink {...context} filename={file.filename} fragment={file.fragment} title={title}>
      {children}
    </SignedFileLink>
  );
}

function SignedFileLink({
  jobId,
  runId,
  filename,
  fragment,
  title,
  children,
}: Context & { filename: string; fragment: string; title?: string; children?: ReactNode }) {
  const client = useQueryClient();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const open = async () => {
    // 사용자 클릭 시 창을 먼저 열어 비동기 URL 발급 뒤 팝업 차단을 피한다.
    const target = window.open("about:blank", "_blank");
    if (!target) {
      setError("파일을 열려면 팝업을 허용해 주세요.");
      return;
    }
    target.opener = null;
    setPending(true);
    setError("");
    try {
      const { url } = await client.fetchQuery(runFileUrlQueryOptions(jobId, runId, filename));
      target.location.replace(url + fragment);
    } catch (cause) {
      target.close();
      setError(cause instanceof Error ? cause.message : "파일 링크를 열지 못했습니다.");
    } finally {
      setPending(false);
    }
  };
  return (
    <span>
      <button
        type="button"
        title={title}
        disabled={pending}
        className="text-primary cursor-pointer underline disabled:opacity-50"
        onClick={(event) => {
          event.stopPropagation();
          void open();
        }}
        onKeyDown={(event) => event.stopPropagation()}
      >
        {children}
        {pending ? " (여는 중)" : ""}
      </button>
      {error ? (
        <span role="status" className="text-status-error ml-2 text-xs">
          {error}
        </span>
      ) : null}
    </span>
  );
}
