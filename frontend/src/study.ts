import type { Card, Settings } from "./api";
export type WeakTopic = {
  key: string;
  topic: string;
  ids: number[];
  passed: number;
  total: number;
  lapses: number;
};
export function rate(n: number, total: number) {
  return total ? Math.round((n / total) * 100) + "%" : "—";
}
export type Today = {
  weak: WeakTopic[];
  day: string;
  days: Record<string, { goal: number; done: number }>;
  streak: number;
  wins: number;
  started: boolean;
  checked: boolean;
  goal: number;
  done: number;
  total: number;
  answered: number;
  fresh: number;
  sweep: number;
};
export function calendar(day: string) {
  const end = new Date(day + "T00:00:00Z");
  const first = +end - (364 + ((end.getUTCDay() + 6) % 7)) * 86400000;
  return Array.from({ length: 371 }, (_, i) =>
    new Date(first + i * 86400000).toISOString().slice(0, 10),
  );
}
export function canPractice(q: Card) {
  return !q.paused && !q.reference;
}
export function exportCandidates(
  cards: Card[],
  tier: string,
  category: string,
  onlyMissing = true,
) {
  return cards.filter(
    (q) =>
      canPractice(q) &&
      q.answer_short &&
      q.points.length &&
      (!onlyMissing || q.mcqs === 0) &&
      (!tier || q.tier === tier) &&
      (!category || q.id.split("-")[0] === category),
  );
}
export function nextTier(cards: Card[], cfg: Settings) {
  const active = cards.filter(
    (q) =>
      canPractice(q) &&
      (!q.project || cfg.projects) &&
      cfg.tiers.includes(q.tier),
  );
  if (!active.length || active.some((q) => q.level === 0)) return;
  if (!cfg.tiers.includes("common")) return "common";
  if (!cfg.tiers.includes("extended")) return "extended";
}
