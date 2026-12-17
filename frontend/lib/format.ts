const dateTime = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short" });

export function formatDateTime(value: string): string {
  return dateTime.format(new Date(value));
}

const date = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium" });

export function formatDate(value: string): string {
  return date.format(new Date(value));
}

/** The value of a date field ("2027-03-31") as the end of that day in the user's time zone. */
export function endOfDay(day: string): string {
  return new Date(`${day}T23:59:59`).toISOString();
}

/** The local day of a moment, for a date field. */
export function dayOf(value: string): string {
  const moment = new Date(value);
  const offset = moment.getTimezoneOffset() * 60_000;
  return new Date(moment.getTime() - offset).toISOString().slice(0, 10);
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} bytes`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/** Shortens at a word where possible. */
export function shorten(text: string, length: number): string {
  const line = text.split(/\s+/).join(" ").trim();
  if (line.length <= length) return line;
  const cut = line.slice(0, length - 1);
  const space = cut.lastIndexOf(" ");
  return `${space > length / 2 ? cut.slice(0, space) : cut}…`;
}

const ROLE_NAMES: Record<string, string> = {
  junior: "Junior employee",
  mentor: "Senior mentor",
  reviewer: "Knowledge reviewer",
  admin: "Administrator",
};

export function roleNames(roles: string[]): string {
  return roles.map((role) => ROLE_NAMES[role] ?? role).join(", ");
}
