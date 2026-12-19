import { useCurrentUser } from "@/features/auth/session";
import type { WorkSchedule } from "@/types/api";

/** Times in a person's own time zone (slice 7.1). The API always sends and gets exact moments. */

export function deviceTimeZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
}

/** The one chosen in the profile, or else the one of this device. */
export function useTimeZone(): string {
  return useCurrentUser().time_zone || deviceTimeZone();
}

/** For a list to choose from, with the present value even when the browser does not know it. */
export function timeZones(present: string[]): string[] {
  return [...new Set([...Intl.supportedValuesOf("timeZone"), "UTC", ...present])].toSorted();
}

/** "Mon, 21 Dec 2026, 10:00–10:30". */
export function formatSlot(start: string, end: string, timeZone: string): string {
  const day = new Intl.DateTimeFormat("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone,
  });
  const time = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", timeZone });
  const from = new Date(start);
  const to = new Date(end);
  const endDay = day.format(to) === day.format(from) ? "" : `${day.format(to)}, `;
  return `${day.format(from)}, ${time.format(from)}–${endDay}${time.format(to)}`;
}

/** What a clock in this zone shows at a moment, written as if it were UTC. */
function clockAt(moment: number, timeZone: string): number {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone,
    hourCycle: "h23",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).formatToParts(moment);
  const get = (type: string) => Number(parts.find((part) => part.type === type)?.value);
  return Date.UTC(get("year"), get("month") - 1, get("day"), get("hour"), get("minute"));
}

/** The value of a `datetime-local` field ("2026-12-21T10:00") read as a time in this zone. */
export function toMoment(local: string, timeZone: string): Date {
  const wanted = Date.parse(`${local}Z`);
  // The second step corrects the first one when the clock changes in between.
  const first = wanted - (clockAt(wanted, timeZone) - wanted);
  return new Date(first + (wanted - clockAt(first, timeZone)));
}

/** A slot for the API from a field's value and a length in minutes, or null when it is empty. */
export function slotFrom(local: string, minutes: number, timeZone: string) {
  if (!local) return null;
  const start = toMoment(local, timeZone);
  if (Number.isNaN(start.getTime())) return null;
  const end = new Date(start.getTime() + minutes * 60_000);
  return { start_at: start.toISOString(), end_at: end.toISOString() };
}

export const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

/** "Mon, Tue, Wed 09:00–17:00 (Asia/Kolkata)". */
export function scheduleText({ days, start, end, time_zone }: WorkSchedule): string {
  return `${days.map((day) => DAYS[day]).join(", ")} ${start}–${end} (${time_zone})`;
}
