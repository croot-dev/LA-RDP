import { z } from "zod";

export const provenance = z.object({
  source_id: z.string(),
  source_uri: z.string(),
  source_hash: z.string(),
  collected_at: z.string(),
  producer: z.string(),
});

export const lineageEdge = z.object({
  operation_id: z.string(),
  step: z.string(),
  input_digests: z.array(z.string()).default([]),
  output_digests: z.array(z.string()).default([]),
});

export const execution = z.object({
  operation_id: z.string(),
  step: z.string(),
  operation_version: z.string(),
  engine_digest: z.string(),
  model_version: z.string().nullable().default(null),
  prompt_version: z.string().nullable().default(null),
});

export const lineageView = z.object({
  pack_id: z.string(),
  classification: z.string(),
  policy_version: z.string(),
  provenance: z.array(provenance).default([]),
  lineage: z.array(lineageEdge).default([]),
  execution: z.array(execution).default([]),
});

export type LineageScreen = z.infer<typeof lineageView>;
