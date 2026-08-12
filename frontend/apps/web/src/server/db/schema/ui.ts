// **Drizzle 이 소유하는 것은 UI 의 상태뿐이다** — 저장한 검색, 대시보드 배치, 사용자 설정.
//
// 문서·번들·거버넌스 판정은 Python API 가 진실이며 BFF 는 그것을 «지나가게» 한다.
// 이 선을 넘으면 백엔드 스키마를 바꿀 때마다 프론트가 깨지고, 경계는 이름만 남는다.
// 집행: tests/architecture/test_05_frontend_boundary.py
import { jsonb, pgSchema, text, timestamp, uuid } from "drizzle-orm/pg-core";

export const uiSchema = pgSchema("ardp_ui");

export const savedSearch = uiSchema.table("saved_search", {
  id: uuid("id").primaryKey().defaultRandom(),
  owner: text("owner").notNull(),
  label: text("label").notNull(),
  query: text("query").notNull(),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});

export const dashboardLayout = uiSchema.table("dashboard_layout", {
  id: uuid("id").primaryKey().defaultRandom(),
  owner: text("owner").notNull(),
  layout: jsonb("layout").notNull(),
  updatedAt: timestamp("updated_at").defaultNow().notNull(),
});
