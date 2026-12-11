// Dates are plain "YYYY-MM-DD" strings. All arithmetic is done in UTC so that
// a day never shifts because of the viewer's timezone.
export function today() {
  const now = new Date();
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
  return now.toISOString().slice(0, 10);
}

export function addDays(day, count) {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + count);
  return date.toISOString().slice(0, 10);
}

export function format(day, options) {
  return new Intl.DateTimeFormat("en-IN", { ...options, timeZone: "UTC" }).format(
    new Date(`${day}T00:00:00Z`),
  );
}
