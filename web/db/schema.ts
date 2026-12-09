import { index, integer, sqliteTable, text } from "drizzle-orm/sqlite-core";

export const books = sqliteTable("ag_books", {
  id: text().primaryKey(), owner: text().notNull(), title: text().notNull(),
  page: integer().notNull().default(1), bytes: integer().notNull(), created: integer().notNull(),
}, (t) => [index("ag_books_owner").on(t.owner, t.created)]);

export const threads = sqliteTable("ag_threads", {
  id: text().primaryKey(), owner: text().notNull(), book: text().notNull(),
  title: text().notNull(), revision: integer().notNull().default(0), created: integer().notNull(),
}, (t) => [index("ag_threads_owner_book").on(t.owner, t.book, t.created)]);

export const turns = sqliteTable("ag_turns", {
  id: text().primaryKey(), owner: text().notNull(), thread: text().notNull(),
  question: text().notNull(), answer: text().notNull(), page: integer().notNull(), created: integer().notNull(),
}, (t) => [index("ag_turns_owner_thread").on(t.owner, t.thread, t.created)]);

export const exams = sqliteTable("ag_exams", {
  id: text().primaryKey(), owner: text().notNull(), title: text().notNull(),
  paper: text().notNull(), answers: text().notNull().default("{}"), outcome: text(), created: integer().notNull(), deadline: integer(),
}, (t) => [index("ag_exams_owner").on(t.owner, t.created)]);

export const emailSessions = sqliteTable("ag_email_sessions", {
  digest: text().primaryKey(), owner: text().notNull(), email: text().notNull(), expires: integer().notNull(),
}, (t) => [index("ag_email_sessions_expires").on(t.expires)]);

export const authLimits = sqliteTable("ag_auth_limits", {
  bucket: text().primaryKey(), count: integer().notNull(), expires: integer().notNull(),
}, (t) => [index("ag_auth_limits_expires").on(t.expires)]);

export const accountClaims = sqliteTable("ag_account_claims", {
  legacy: text().primaryKey(), owner: text().notNull(), created: integer().notNull(),
});
