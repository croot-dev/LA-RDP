import { z } from "zod";

export const classification = z.enum(["public", "internal", "confidential", "restricted"]);

export const dataPackRow = z.object({
  pack_id: z.string(),
  run_id: z.string(),
  partition: z.string().nullable().default(null),
  created_at: z.string(),
  classification: classification.catch("internal"),
  policy_version: z.string().default("0"),
  record_count: z.number(),
  // 계보 화면으로 넘어갈 때 쓰는 «팩 자체»의 주소.
  // 카탈로그 포인터(published_uri)를 넘기면 팩이 아니라 포인터를 열게 된다.
  uri: z.string(),
  published_uri: z.string().default(""),
});

export const dataPackList = z.array(dataPackRow);
export type DataPackRow = z.infer<typeof dataPackRow>;
