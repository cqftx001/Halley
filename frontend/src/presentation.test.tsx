import * as client from "./api";
import { onDismiss } from "./shortcuts";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test, vi } from "vitest";
import { Exercise, type Session } from "./Exercise";
import { Bank, ImportPage, exportPack } from "./Library";
import { inlineCode } from "./inlineCode";
import type { Card, Settings } from "./api";

test("练习和题库共用知识点显示名，题干按行内代码渲染", () => {
  const q = {
    id: "Java-1.1",
    title: "`get()` 和 `put()` 有何区别？",
    topic: "集合（合计 13）",
    points: ["甲"],
    refs: [],
    tier: "core",
    stage: 0,
    freq_by_company: {},
  } as unknown as Card;
  const session = {
    kind: "daily",
    item: q,
    mcq: null,
    answered: 0,
    total: 1,
  } as Session;
  for (const page of [
    <Bank cards={[q]} start={vi.fn()} />,
    <Exercise session={session} next={vi.fn()} reload={vi.fn()} />,
  ]) {
    const html = renderToStaticMarkup(page);
    expect(html).toContain("集合");
    expect(html).not.toContain("合计");
    expect(html).toContain("<code>get()</code> 和 <code>put()</code>");
  }
  expect(q.topic).toBe("集合（合计 13）");
});

test("题干里的 HTML 作为普通文本，未配对的反引号保留", () => {
  const html = renderToStaticMarkup(
    <>{inlineCode("比较 `List<T>` 和 <img>，保留 `未闭合")}</>,
  );
  expect(html).toBe(
    "比较 <code>List&lt;T&gt;</code> 和 &lt;img&gt;，保留 `未闭合",
  );
});

test("仓库名和地址或本地目录有可见分隔符", () => {
  const config = {
    interview: "",
    interview_url: "https://github.com/cqftx001/Interview.md",
    interview_branch: "main",
    mynotes: "/tmp/myNotes",
  } as Settings;
  const html = renderToStaticMarkup(
    <ImportPage cards={[]} notify={vi.fn()} reload={vi.fn()} config={config} />,
  );
  expect(html).toContain(
    "Interview.md · https://github.com/cqftx001/Interview.md · main",
  );
  expect(html).toContain("myNotes · 本地 · /tmp/myNotes");
});

test("快捷键面板仅在外部点击或 Esc 时关闭，关闭后移除监听", () => {
  const doc = new EventTarget();
  const panel = { ownerDocument: doc } as HTMLElement;
  const close = vi.fn();
  const stop = onDismiss(panel, close);
  const inside = new Event("click");
  vi.spyOn(inside, "composedPath").mockReturnValue([panel, doc]);
  const press = (key: string) =>
    doc.dispatchEvent(Object.assign(new Event("keydown"), { key }));
  doc.dispatchEvent(inside);
  press("Enter");
  expect(close).not.toHaveBeenCalled();
  press("Escape");
  expect(close).toHaveBeenCalledTimes(1);
  doc.dispatchEvent(new Event("click"));
  expect(close).toHaveBeenCalledTimes(2);
  stop();
  press("Escape");
  doc.dispatchEvent(new Event("click"));
  expect(close).toHaveBeenCalledTimes(2);
});

test("下载提示按后端返回的多批次题数求和，失败时不提示成功", async () => {
  const data = { packs: [{ input: [{}, {}] }, { input: [{}] }] };
  const notify = vi.fn();
  const download = vi.spyOn(client, "download").mockImplementation(() => {});
  vi.spyOn(client, "api")
    .mockResolvedValueOnce(data)
    .mockRejectedValueOnce(new Error("生成失败"));
  try {
    await exportPack([1, 2, 3, 4], notify);
    expect(download).toHaveBeenCalledWith(data, "halley-mcq.json");
    expect(notify).toHaveBeenLastCalledWith(
      "已发起下载 · halley-mcq.json · 3 题",
    );
    await exportPack([1], notify);
    expect(download).toHaveBeenCalledTimes(1);
    expect(notify).toHaveBeenLastCalledWith("生成失败");
  } finally {
    vi.restoreAllMocks();
  }
});
