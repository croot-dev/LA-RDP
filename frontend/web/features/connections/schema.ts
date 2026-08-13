import { z } from "zod";

// door 가 돌려주는 것을 «경계에서» 검증한다.
//
// door 는 컴포넌트의 응답을 손대지 않고 그대로 넘긴다(gateway.py). 그래서 계약의
// 주인은 DataConnector 이고, 여기 있는 것은 «읽는 쪽의 방어»다. 필드가 늘어도
// 화면은 안 깨지고, 필드가 사라지면 여기서 잡힌다.

export const connectionKind = z.enum(["filesystem", "postgresql", "oracle", "mysql"]);

// 화면의 Connection 표에 그대로 나오는 상태.
export const connectionState = z.enum(["unchecked", "ok", "error"]);

export const connection = z.object({
  id: z.string(),
  name: z.string(),
  kind: connectionKind.catch("filesystem"),
  root_path: z.string().default(""),
  state: connectionState.catch("unchecked"),
  // 실패했을 때 «왜»를 담는다. 「안 된다」만 보여주면 고객이 할 수 있는 일이 없다.
  message: z.string().default(""),
  checked_at: z.string().default(""),
});

export const connectionList = z.array(connection);

export type Connection = z.infer<typeof connection>;
export type ConnectionState = z.infer<typeof connectionState>;

export const connectionCheck = z.object({
  ok: z.boolean(),
  message: z.string().default(""),
});
