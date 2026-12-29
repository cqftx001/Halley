import { expect, test } from "vitest";
import { topicLabel } from "./topic";

test("仅去掉知识点末尾的合计次数", () => {
  expect(topicLabel("缓存（合计 12）")).toBe("缓存");
  expect(topicLabel("并发（Java）　（合计3） ")).toBe("并发（Java）");
  expect(topicLabel("索引（合计 2）与锁")).toBe("索引（合计 2）与锁");
  expect(topicLabel("事务（隔离级别）")).toBe("事务（隔离级别）");
});
