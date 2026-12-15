import type { components } from "./schema";
export const departments = [
  "SALES",
  "OPS",
  "DOCS",
  "FIN",
  "CUS",
  "EXC",
  "INFO",
] as const;
export const categories = [
  "quotation",
  "operations",
  "documentation",
  "finance",
  "customs",
  "exception",
  "information",
] as const;
export type Category = components["schemas"]["Category"];
export type Task = components["schemas"]["TaskView"];
export type Draft = components["schemas"]["DraftView"];
export type EmailDetail = components["schemas"]["EmailDetail"];
export type EmailSummary = components["schemas"]["EmailView"];
