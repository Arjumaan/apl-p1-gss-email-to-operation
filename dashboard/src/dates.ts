/** Display every absolute timestamp in the branch's fixed time zone. */
export function formatDate(value: string | null | undefined): string {
  if (!value || Number.isNaN(new Date(value).getTime())) return "—";
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata",
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  }).formatToParts(new Date(value));
  const part = (name: Intl.DateTimeFormatPartTypes) =>
    parts.find((item) => item.type === name)?.value || "";
  return `${part("day")} ${part("month")} ${part("year")}, ${Number(part("hour"))}:${part("minute")} ${part("dayPeriod").toUpperCase()}`;
}
