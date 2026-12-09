const HOUR = 3600e3;
// local days are cut at standard time all winter, as the data files cut them
const OFFSET = -8 * HOUR;
const SLOTS = 24;

const asDate = (instant) => (instant instanceof Date ? instant : new Date(instant));

const pacific = (options) => new Intl.DateTimeFormat("en-US", { timeZone: "America/Los_Angeles", ...options });
const CLOCK = pacific({ hour: "numeric", minute: "2-digit", hour12: true });
const DATE = pacific({ day: "numeric", month: "long" });
const DAY = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", weekday: "short", day: "numeric", month: "short" });
const DAY_AT = pacific({ weekday: "short", day: "numeric", month: "short" });
const HOUR_OF = pacific({ year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", hourCycle: "h23" });

function parts(format, date) {
  return Object.fromEntries(format.formatToParts(date).map((p) => [p.type, p.value]));
}

/** The local day ("YYYY-MM-DD") an instant falls in. */
export function dayOf(instant) {
  return new Date(asDate(instant).getTime() + OFFSET).toISOString().slice(0, 10);
}

/** The n days before a day, oldest first. */
export function daysBefore(day, n) {
  const noon = Date.parse(`${day}T12:00Z`);
  return Array.from({ length: n }, (_, i) => new Date(noon - (n - i) * 24 * HOUR).toISOString().slice(0, 10));
}

/** When slot k of a day begins; firstValid is the end of the day's first hour. */
export function slotStart(k, firstValid) {
  return new Date(asDate(firstValid).getTime() + (k - 1) * HOUR);
}

/** Which of a day's 24 slots an instant falls in, or null if it is another day. */
export function slot(instant, firstValid) {
  const k = Math.floor((asDate(instant) - slotStart(0, firstValid)) / HOUR);
  return k >= 0 && k < SLOTS ? k : null;
}

/** Pacific wall-clock time, "6 am" or "5:30 pm". */
export function clock(instant) {
  const { hour, minute, dayPeriod } = parts(CLOCK, asDate(instant));
  if (minute !== "00") return `${hour}:${minute} ${dayPeriod.toLowerCase()}`;
  if (hour === "12") return dayPeriod === "AM" ? "midnight" : "noon";
  return `${hour} ${dayPeriod.toLowerCase()}`;
}

/** The Pacific date of an instant, "5 December". */
export function dateLabel(instant) {
  const { day, month } = parts(DATE, asDate(instant));
  return `${day} ${month}`;
}

/** A local day as "Tue 8 Dec". */
export function dayLabel(day) {
  const { weekday, day: date, month } = parts(DAY, new Date(`${day}T12:00Z`));
  return `${weekday} ${date} ${month}`;
}

/** The Pacific day an instant falls on, "Tue 8 Dec". */
export function dayAt(instant) {
  const { weekday, day, month } = parts(DAY_AT, asDate(instant));
  return `${weekday} ${day} ${month}`;
}

/** The n days after a day, nearest first. */
export function daysAfter(day, n) {
  const noon = Date.parse(`${day}T12:00Z`);
  return Array.from({ length: n }, (_, i) => new Date(noon + (i + 1) * 24 * HOUR).toISOString().slice(0, 10));
}

/** The Pacific date and hour on the clock at an instant. */
export function hourOf(instant) {
  const { year, month, day, hour } = parts(HOUR_OF, asDate(instant));
  return { day: `${year}-${month}-${day}`, hour: Number(hour) };
}

/** The instant ("YYYY-MM-DDTHH:00Z") that a Pacific date and hour name. */
export function instantOf(day, hour) {
  const [year, month, date] = day.split("-").map(Number);
  // standard time is eight hours behind UTC, daylight time seven
  const tries = [8, 7].map((behind) => new Date(Date.UTC(year, month - 1, date, hour + behind)));
  const hit = tries.find((t) => hourOf(t).day === day && hourOf(t).hour === hour) ?? tries[0];
  return `${hit.toISOString().slice(0, 13)}:00Z`;
}

export function ageHours(iso, now) {
  return (now - asDate(iso)) / HOUR;
}

/** The spec greys a page whose newest hour is more than six hours old. */
export function isStale(issued, now) {
  return ageHours(issued, now) > 6;
}
