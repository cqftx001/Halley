import { test, expect } from "vitest";
import { calendar, exportCandidates, nextTier, rate } from "./study";
import type { Card, Settings } from "./api";
test("跨年，周一开头，包含今天", () => {
  const days = calendar("2027-01-01");
  expect(days).toHaveLength(371);
  expect(new Date(days[0]).getUTCDay()).toBe(1);
  expect(days).toContain("2027-01-01");
});
test("已停用项目和只读参考不阻止扩大范围", () => {
  const cfg = { tiers: ["core"], projects: true } as Settings;
  expect(nextTier([], cfg)).toBeUndefined();
  expect(
    nextTier(
      [
        { tier: "core", level: 1 },
        { tier: "core", level: 0, paused: true },
        { tier: "core", level: 0, reference: true },
      ] as Card[],
      cfg,
    ),
  ).toBe("common");
});

test("区分没有练习和全部未通过", () => {
  expect(rate(0, 0)).toBe("—");
  expect(rate(0, 3)).toBe("0%");
  expect(rate(2, 3)).toBe("67%");
});

test("生成包默认去掉已有选择题，取消勾选仍遵守题库范围", () => {
  const base = { tier: "core", points: ["甲"], answer_short: "短答", mcqs: 0 };
  const cards = [
    { ...base, id: "Java-1.1" },
    { ...base, id: "Java-1.2", mcqs: 2 },
    { ...base, id: "Java-1.3", points: [] },
    { ...base, id: "Java-1.4", answer_short: "" },
    { ...base, id: "Java-1.5", paused: true },
    { ...base, id: "Java-1.6", reference: true },
    { ...base, id: "Java-1.7", tier: "extended" },
    { ...base, id: "Redis-1.1" },
  ] as Card[];
  expect(exportCandidates(cards, "core", "Java")).toEqual([cards[0]]);
  expect(exportCandidates(cards, "core", "Java", false)).toEqual(
    cards.slice(0, 2),
  );
  expect(exportCandidates(cards, "", "", true)).toEqual([
    cards[0],
    cards[6],
    cards[7],
  ]);
  expect(exportCandidates([cards[1]], "", "")).toHaveLength(0);
});
