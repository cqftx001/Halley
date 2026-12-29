import { test, expect } from "vitest";
import { appendTranscript, togglePoint, initialMode } from "./answer";
test("语音只追加，不覆盖手打内容或重复换行", () => {
  expect(appendTranscript("先打字", " 口述补充 ")).toBe("先打字\n口述补充");
  expect(appendTranscript("文字\n", "第二段")).toBe("文字\n第二段");
  expect(appendTranscript("原文", "  ")).toBe("原文");
  expect(appendTranscript("", "第一段")).toBe("第一段");
});
test("多选不限制为四个要点，可取消", () => {
  expect(togglePoint([0, 1, 2, 3], 5)).toEqual([0, 1, 2, 3, 5]);
  expect(togglePoint([1, 3, 4], 3)).toEqual([1, 4]);
});
test.each([
  [0, true, false, "points"],
  [0, true, true, "mcq"],
  [0, false, false, "self"],
  [0, false, true, "mcq"],
  [2, true, false, "points"],
  [2, true, true, "mcq"],
  [2, false, false, "self"],
  [2, false, true, "mcq"],
  [3, true, false, "text"],
  [3, true, true, "text"],
  [3, false, false, "self"],
  [3, false, true, "mcq"],
] as const)(
  "阶段 %i，有得分点 %s，有选择题 %s，默认 %s",
  (stage, points, mcq, expected) => {
    expect(initialMode(false, stage, points, mcq, false)).toBe(expected);
  },
);
test("已查看要点的轮次刷新后保持多选", () => {
  expect(initialMode(false, 3, true, true, true)).toBe("points");
  expect(initialMode(false, 0, true, true, true)).toBe("points");
});
test("扫盲区优先选择题，无选择题时使用要点多选", () => {
  expect(initialMode(true, 0, true, true, false)).toBe("mcq");
  expect(initialMode(true, 0, true, false, false)).toBe("points");
  expect(initialMode(true, 3, true, false, true)).toBe("points");
});
