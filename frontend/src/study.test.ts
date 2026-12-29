import { test, expect } from "vitest";
import { calendar, nextTier } from "./study";
import type { Card, Settings } from "./api";
test("跨年，周一开头，包含今天", () => {
  const days = calendar("2027-01-01");
  expect(days).toHaveLength(371);
  expect(new Date(days[0]).getUTCDay()).toBe(1);
  expect(days).toContain("2027-01-01");
});
test("已停用项目不阻止扩大范围", () => {
  const cfg = { tiers: ["core"], projects: true } as Settings;
  expect(nextTier([], cfg)).toBeUndefined();
  expect(
    nextTier(
      [
        { tier: "core", level: 1 },
        { tier: "core", level: 0, paused: true },
      ] as Card[],
      cfg,
    ),
  ).toBe("common");
});
