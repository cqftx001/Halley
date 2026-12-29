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
test("刷新保持已查看状态，未查看的高阶段优先自己回答", () => {
  expect(initialMode(false, 3, true, true, true)).toBe("points");
  expect(initialMode(false, 3, true, true, false)).toBe("text");
  expect(initialMode(false, 0, false, false, false)).toBe("self");
  expect(initialMode(true, 0, true, true, false)).toBe("mcq");
});
