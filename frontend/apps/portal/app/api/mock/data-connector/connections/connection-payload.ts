import { z } from "zod";

const baseSchema = z.object({
  connection_name: z.string().trim().min(1),
  connection_type: z.enum(["postgresql", "ftp"]),
  host: z.string().trim().min(1),
  port: z.number().int().min(1).max(65535),
  username: z.string().trim().min(1),
  password: z.string().min(1).optional(),
  /** 필수 여부는 연결 유형에 따라 상이. {@link requireDatabaseName} 참고. */
  default_path: z.string().trim(),
  config: z.record(z.string(), z.unknown()),
  connection_id: z.string().min(1).optional(),
});

export type ConnectionPayload = z.infer<typeof baseSchema>;

/**
 * PostgreSQL 연결에 한해 `default_path`(데이터베이스명) 필수 검증.
 *
 * @param value - 스키마 1차 검증을 통과한 payload
 * @param ctx - zod refinement 컨텍스트. 위반 시 이슈 추가
 */
function requireDatabaseName(value: ConnectionPayload, ctx: z.RefinementCtx) {
  if (value.connection_type !== "postgresql" || value.default_path.length > 0) return;
  ctx.addIssue({
    code: z.ZodIssueCode.custom,
    path: ["default_path"],
    message: "데이터베이스명이 필요하다",
  });
}

export function parseConnectionPayload(value: unknown, options: { passwordRequired: boolean }) {
  const schema = options.passwordRequired
    ? baseSchema.extend({ password: z.string().min(1) })
    : baseSchema;
  return schema.superRefine(requireDatabaseName).safeParse(value);
}
