const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];

/** First and last day from EVENT_DATES text such as "20-21 December 2026" or "20 Dec 2026". */
export function parseEventDates(text: string | undefined): { start: Date; end: Date } | null {
  const m = /(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?\s+([A-Za-z]{3,})\.?,?\s+(\d{4})/.exec(text ?? "");
  if (!m) return null;
  const month = MONTHS.indexOf((m[3] ?? "").slice(0, 3).toLowerCase());
  if (month < 0) return null;
  const year = Number(m[4]);
  const start = new Date(year, month, Number(m[1]));
  const end = new Date(year, month, Number(m[2] ?? m[1]), 23, 59, 59);
  return { start, end };
}

export type EventPhase = "Before the event" | "Event in progress" | "Event finished";

/** Where today sits relative to the event, plus a short countdown label. */
export function eventClock(text: string | undefined, now = new Date()): { phase: EventPhase; label: string } | null {
  const dates = parseEventDates(text);
  if (!dates) return null;
  const day = 86_400_000;
  if (now < dates.start) {
    const days = Math.ceil((dates.start.getTime() - now.getTime()) / day);
    return { phase: "Before the event", label: days === 1 ? "Starts tomorrow" : `${days} days to go` };
  }
  if (now <= dates.end) return { phase: "Event in progress", label: "Happening now" };
  const days = Math.floor((now.getTime() - dates.end.getTime()) / day);
  return { phase: "Event finished", label: days === 0 ? "Ended today" : `Ended ${days} day${days === 1 ? "" : "s"} ago` };
}

/** "Good morning" etc. in India time. */
export function greeting(now = new Date()): string {
  const hour = Number(new Intl.DateTimeFormat("en-IN", { hour: "numeric", hourCycle: "h23", timeZone: "Asia/Kolkata" }).format(now));
  return hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
}
