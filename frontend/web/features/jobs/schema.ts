import { z } from "zod";

// 수집 정의(spec)와 그 안의 파일. 화면의 «Job 생성 → Source 설정» 이 이것을 만든다.

export const specState = z.enum(["draft", "applied"]);

export const spec = z.object({
  id: z.string(),
  name: z.string(),
  connection_id: z.string(),
  options: z.object({ include_archives: z.boolean().default(false) }).default({
    include_archives: false,
  }),
  state: specState.catch("draft"),
  created_at: z.string().default(""),
});

export const scanState = z.enum(["running", "done", "failed", "cancelled"]);

export const scan = z.object({
  id: z.string(),
  connection_id: z.string(),
  spec_id: z.string().nullable().default(null),
  state: scanState.catch("running"),
  summary: z
    .object({
      files: z.number().default(0),
      total_bytes: z.number().default(0),
      // 읽지 못한 디렉터리. **비어 있는 것과 못 읽는 것은 다르다** —
      // 삼키면 권한 문제가 「폴더가 비었네」로 보인다.
      unreadable: z.array(z.string()).default([]),
    })
    .default({ files: 0, total_bytes: 0, unreadable: [] }),
  error: z.string().default(""),
});

export const collectState = z.enum(["pending", "collected", "failed"]);

export const specFile = z.object({
  id: z.string(),
  path: z.string(),
  name: z.string(),
  ext: z.string().default(""),
  size_bytes: z.number().default(0),
  modified_at: z.string().default(""),
  selected: z.boolean().default(false),
  // 제외는 선택과 «따로»다. 선택을 풀면 「고른 적 없다」, 제외하면
  // 「골랐지만 이번엔 뺀다」 — 한 플래그로 합치면 그 구분이 사라진다.
  excluded: z.boolean().default(false),
  collect_state: collectState.catch("pending"),
  object_key: z.string().default(""),
  source_hash: z.string().default(""),
});

// 화면이 «총 237개 · 12페이지»를 그리려면 페이지와 총계가 같이 와야 한다.
export const filePage = z.object({
  files: z.array(specFile),
  total: z.number().default(0),
});

export type Spec = z.infer<typeof spec>;
export type Scan = z.infer<typeof scan>;
export type SpecFile = z.infer<typeof specFile>;
export type FilePage = z.infer<typeof filePage>;
