import { inlineCode } from "./inlineCode";
import { topicLabel } from "./topic";
import { canPractice, exportCandidates } from "./study";
import { useState, useEffect } from "react";
import { api, download, labels, tiers, type Card, type Props } from "./api";
type Report = {
  token: string;
  tiers: Record<string, number>;
  added: string[];
  changed: string[];
  removed: string[];
  warnings: string[];
  section_sources?: {
    id: string;
    topic: string;
    freq: number;
    refs: Card["refs"];
  }[];
  unchanged: number;
  stamp?: string;
  sources?: Record<
    string,
    { local?: boolean; branch?: string; commit?: string }
  >;
};
function Revisions({ report }: { report: Report }) {
  return (
    <>
      {!!report.section_sources?.length && (
        <details>
          <summary>
            章节来源 {report.section_sources.length} · 不计入卡片数
          </summary>
          {report.section_sources.map((group) => (
            <details key={group.id}>
              <summary>
                {group.id} · {topicLabel(group.topic)} · 来源频次 {group.freq} ·
                原题 {group.refs.length} 条
              </summary>
              {group.refs.map((r) => (
                <p key={r.id}>
                  {r.id}　{r.text}
                </p>
              ))}
            </details>
          ))}
        </details>
      )}
      {Object.entries(report.sources || {}).map(([label, source]) => (
        <small key={label}>
          {label} ·{" "}
          {source.local
            ? "本地目录"
            : source.branch + " · " + source.commit?.slice(0, 10)}
        </small>
      ))}
    </>
  );
}
const template = [
  {
    id: "Java-1.1",
    topic: "知识点",
    title: "请填写问题",
    answer_short: "请填写参考答案",
    points: ["得分点一", "得分点二"],
    freq: 10,
  },
];
export function ImportPage({ notify, reload, config }: Props) {
  const [failure, setFailure] = useState("");
  const [batch, setBatch] = useState<object>({}),
    [report, setReport] = useState<Report>(),
    [busy, setBusy] = useState(false),
    [runs, setRuns] = useState<Report[]>([]);
  useEffect(() => {
    api<Report[]>("import/runs")
      .then(setRuns)
      .catch((e) => notify(e.message));
  }, [report]);
  async function run(input: object, apply = false) {
    setBusy(true);
    setFailure("");
    setReport(undefined);
    try {
      const r = await api<Report>(
        "import/" + (apply ? "apply" : "preview"),
        input,
      );
      if (apply) {
        notify("同步完成，已更新本地题库");
        reload();
      } else {
        setBatch(input);
        setReport(r);
      }
    } catch (e) {
      setFailure((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function upload(file: File) {
    try {
      const value = JSON.parse(await file.text());
      await run({ cards: Array.isArray(value) ? value : value.cards });
    } catch {
      notify("请检查 JSON 格式");
    }
  }
  return (
    <>
      <section>
        <h2>同步题源</h2>
        <p>
          {config.interview && config.mynotes
            ? "仅读取指定的本地目录。"
            : "使用系统 Git 更新远程副本，本地目录保持只读。"}
          确认差异后再写入题库。
        </p>
        <div className="path">
          {(["interview", "mynotes"] as const).map((k) => (
            <div key={k}>
              {k === "interview" ? "Interview.md" : "myNotes"} ·{" "}
              {config[k]
                ? "本地 · " + config[k]
                : config[k === "interview" ? "interview_url" : "mynotes_url"] +
                  " · " +
                  config[
                    k === "interview" ? "interview_branch" : "mynotes_branch"
                  ]}
            </div>
          ))}
        </div>
        <div className="row">
          <button disabled={busy} onClick={() => run({ source: true })}>
            预览同步
          </button>
          <a href="#/settings">修改题源</a>
        </div>
      </section>
      <section>
        <h2>导入 JSON 题包</h2>
        <p>适合分批添加题目。未出现在本次题包里的卡片将保留。</p>
        <div className="row">
          <label className="button">
            选择题包
            <input
              hidden
              disabled={busy}
              type="file"
              accept=".json"
              onChange={(e) => {
                const f = e.target.files?.[0];
                e.target.value = "";
                if (f) upload(f);
              }}
            />
          </label>
          <button
            className="ghost"
            onClick={() => download(template, "halley-template.json")}
          >
            下载模板
          </button>
        </div>
      </section>
      {busy && <p role="status">正在检查题源和题库，请稍候…</p>}
      {failure && (
        <section role="alert">
          <h2>同步未完成</h2>
          <p className="bad">{failure}</p>
          <p>没有写入或停用题目。请核对题源设置后重新预览。</p>
        </section>
      )}
      {report && (
        <section>
          <h2>差异预览</h2>
          <Revisions report={report} />
          <p>
            {tiers
              .map((t) => labels[t] + " " + (report.tiers[t] || 0))
              .join("　 ·　 ")}
            　·　未变化 {report.unchanged}
          </p>
          {(
            [
              ["新增", report.added],
              ["变更", report.changed],
              ["停用", report.removed],
              ["提示", report.warnings],
            ] as const
          ).map(([k, a]) => (
            <details key={k}>
              <summary>
                {k} {a.length}
              </summary>
              {a.map((x, i) => (
                <p key={i}>{x}</p>
              ))}
            </details>
          ))}
          <div className="row">
            <button
              disabled={busy}
              onClick={() => run({ ...batch, token: report.token }, true)}
            >
              确认写入
            </button>
            <button className="ghost" onClick={() => setReport(undefined)}>
              取消
            </button>
          </div>
        </section>
      )}
      {runs.length > 0 && (
        <section>
          <h2>最近同步</h2>
          {runs.map((r, i) => (
            <p key={i}>
              {r.stamp} UTC　新增 {r.added.length}　变更 {r.changed.length}
              　停用 {r.removed.length}
              <Revisions report={r} />
            </p>
          ))}
        </section>
      )}
    </>
  );
}
export function Answer({ q, marks = [] }: { q: Card; marks?: string[] }) {
  return (
    <div className="answer">
      <h3>参考答案</h3>
      <div className="prose">{q.answer_short || q.answer_detail}</div>
      {q.points.map((p, i) => (
        <div className="point" key={i}>
          <b>{marks[i] || "·"}</b> {p}
        </div>
      ))}
      {q.answer_detail && q.answer_short && (
        <details>
          <summary>展开详细解答</summary>
          <div className="prose">{q.answer_detail}</div>
        </details>
      )}
      {q.follow_ups.length > 0 && (
        <details>
          <summary>追问 {q.follow_ups.length}</summary>
          {q.follow_ups.map((f, i) => (
            <p key={i}>
              <strong>{inlineCode(f.q)}</strong>
              <br />
              {f.a}
            </p>
          ))}
        </details>
      )}
    </div>
  );
}
export function Sources({ q }: { q: Card }) {
  return q.refs.length ? (
    <details>
      <summary>原始问法 {q.refs.length}</summary>
      {q.refs.map((r) => (
        <p key={r.id}>
          <strong>
            {r.company} · {r.id} · {r.count} 次　{r.month}
          </strong>
          <br />
          {r.text}
        </p>
      ))}
    </details>
  ) : null;
}
export function Bank({
  cards,
  start,
  drill = false,
}: {
  cards: Card[];
  start: (ids: number[]) => void;
  drill?: boolean;
}) {
  const [query, search] = useState(""),
    [tier, setTier] = useState(""),
    [cat, setCat] = useState(""),
    [company, setCompany] = useState(""),
    [only, setOnly] = useState(""),
    [sort, order] = useState("freq"),
    [selected, pick] = useState<Card>();
  const category = (q: Card) => q.id.split("-")[0];
  const visible = cards
    .filter(
      (q) =>
        (!drill || canPractice(q)) &&
        (!cat || cat === category(q)) &&
        (!tier || tier === q.tier) &&
        (!company || q.freq_by_company[company] > 0) &&
        (!only ||
          (only === "new"
            ? !q.reps
            : only === "wrong"
              ? q.last_pass === 0
              : only === "project"
                ? q.project
                : only === "reference"
                  ? q.reference
                  : only === "paused"
                    ? q.paused
                    : q.level === Number(only))) &&
        [q.id, q.title, q.topic]
          .join(" ")
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
    )
    .sort((a, b) =>
      sort === "freq"
        ? b.freq - a.freq
        : sort === "due"
          ? (a.due || "9999").localeCompare(b.due || "9999")
          : a.id.localeCompare(b.id, "en", { numeric: true }),
    );
  return (
    <section>
      <div className="row">
        <input
          aria-label="搜索题目"
          placeholder="搜索题号、题目或知识点"
          value={query}
          onChange={(e) => search(e.target.value)}
        />
        <select
          aria-label="层级"
          value={tier}
          onChange={(e) => setTier(e.target.value)}
        >
          <option value="">全部层级</option>
          {tiers.map((t) => (
            <option value={t} key={t}>
              {labels[t]}
            </option>
          ))}
        </select>
        <select
          aria-label="分类"
          value={cat}
          onChange={(e) => setCat(e.target.value)}
        >
          <option value="">全部分类</option>
          {Array.from(new Set(cards.map(category))).map((c) => (
            <option value={c} key={c}>
              {c === "SH" ? "Aquarius" : c}
            </option>
          ))}
        </select>
        <select
          aria-label="公司"
          value={company}
          onChange={(e) => setCompany(e.target.value)}
        >
          <option value="">全部公司</option>
          {["字节", "腾讯", "百度", "未注明"].map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
        <select
          aria-label="状态"
          value={only}
          onChange={(e) => setOnly(e.target.value)}
        >
          <option value="">全部状态</option>
          <option value="new">未学</option>
          <option value="wrong">错题</option>
          <option value="project">项目题</option>
          {!drill && <option value="reference">只读参考</option>}
          {!drill && <option value="paused">暂时停用</option>}
          {[0, 1, 2, 3].map((n) => (
            <option key={n} value={n}>
              L{n}
            </option>
          ))}
        </select>
      </div>
      <div className="row">
        <strong>{visible.length} 道题</strong>
        <select
          value={sort}
          aria-label="排序"
          onChange={(e) => order(e.target.value)}
        >
          <option value="freq">来源频次优先</option>
          <option value="code">按题号</option>
          <option value="due">按复习日期</option>
        </select>
        <button
          disabled={!visible.some(canPractice)}
          onClick={() =>
            start(
              visible
                .filter(canPractice)
                .slice(0, 20)
                .map((q) => q.uid),
            )
          }
        >
          练习当前范围（最多 20 题）
        </button>
      </div>
      <p>
        网页提要和面灵题单都来自面灵，同一篇面经可能在两批里各计一次，所以字节题的次数可能偏高。
      </p>
      {visible.length ? (
        <table>
          <thead>
            <tr>
              <th>题目</th>
              <th>层级</th>
              <th>来源频次</th>
              <th>掌握 / 阶段</th>
              <th>下次复习</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((q) => (
              <tr key={q.uid} onClick={() => pick(q)}>
                <td>
                  <button className="link">{inlineCode(q.title)}</button>
                  <small>
                    {q.id} · {topicLabel(q.topic)}{" "}
                    {q.reference && " · 只读参考"} {q.paused ? " · 已停用" : ""}
                  </small>
                </td>
                <td>
                  <span className={q.tier}>{labels[q.tier]}</span>
                </td>
                <td>{q.freq}</td>
                <td>{q.reference ? "—" : "L" + q.level + " / " + q.stage}</td>
                <td>{q.due || "未安排"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p>
          没有符合条件的题目。{!cards.length && <a href="#/import">前往导入</a>}
        </p>
      )}
      {selected && (
        <div className="overlay" onClick={() => pick(undefined)}>
          <aside onClick={(e) => e.stopPropagation()}>
            <button className="ghost" onClick={() => pick(undefined)}>
              关闭
            </button>
            <h2>{inlineCode(selected.title)}</h2>
            {selected.reference && <p>只读参考，不参加复习或模拟面试。</p>}
            {selected.warning && <p>{selected.warning}</p>}
            <p>
              {Object.entries(selected.freq_by_company)
                .map(([c, n]) => c + " " + n)
                .join("　")}
            </p>
            <Answer q={selected} />
            <Sources q={selected} />
            <History uid={selected.uid} />
            <p>
              已练 {selected.reps} 次 · 错误 {selected.lapses} 次
            </p>
            <button
              disabled={!canPractice(selected)}
              onClick={() => start([selected.uid])}
            >
              练习本题
            </button>
          </aside>
        </div>
      )}
    </section>
  );
}
export async function exportPack(ids: number[], notify: Props["notify"]) {
  try {
    const data = await api<{ packs: { input: unknown[] }[] }>(
      "packs/mcq/export",
      {
        ids,
      },
    );
    const count = data.packs.reduce((sum, pack) => sum + pack.input.length, 0);
    const name = "halley-mcq.json";
    download(data, name);
    notify(`已发起下载 · ${name} · ${count} 题`);
  } catch (e) {
    notify((e as Error).message);
  }
}

export function Packs({ cards, notify, reload }: Props) {
  const [tier, setTier] = useState("core"),
    [cat, category] = useState(""),
    [onlyMissing, setOnlyMissing] = useState(true),
    [report, show] = useState<string[]>([]);
  const available = exportCandidates(cards, tier, cat, onlyMissing);
  async function upload(f: File) {
    try {
      const r = await api<{ accepted: string[]; errors: string[] }>(
        "packs/mcq/import",
        JSON.parse(await f.text()),
      );
      show(["已导入 " + r.accepted.length + " 组", ...r.errors]);
      reload();
    } catch (e) {
      notify((e as Error).message);
    }
  }
  return (
    <section>
      <h2>离线选择题</h2>
      <p>
        每 30 题一批。把生成包交给 Codex 或 Claude，按包内要求生成后分批上传。
      </p>
      <div className="row">
        <select
          aria-label="选择题层级"
          value={tier}
          onChange={(e) => setTier(e.target.value)}
        >
          <option value="">全部层级</option>
          {tiers.map((t) => (
            <option key={t} value={t}>
              {labels[t]}
            </option>
          ))}
        </select>
        <select
          aria-label="选择题分类"
          value={cat}
          onChange={(e) => category(e.target.value)}
        >
          <option value="">全部分类</option>
          {Array.from(new Set(cards.map((q) => q.id.split("-")[0]))).map(
            (c) => (
              <option key={c}>{c}</option>
            ),
          )}
        </select>
        <label>
          <input
            type="checkbox"
            checked={onlyMissing}
            onChange={(e) => setOnlyMissing(e.target.checked)}
          />{" "}
          只导出还没有选择题的题
        </label>
        <button
          disabled={!available.length}
          onClick={() =>
            exportPack(
              available.map((q) => q.uid),
              notify,
            )
          }
        >
          导出生成包 · {available.length} 题
        </button>
        {!onlyMissing && (
          <small>重新生成并导入后，会替换这些题已有的选择题。</small>
        )}
        <label className="button ghost">
          导入生成结果
          <input
            hidden
            type="file"
            accept=".json"
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (f) upload(f);
            }}
          />
        </label>
      </div>
      {report.map((line, i) => (
        <p key={i}>{line}</p>
      ))}
    </section>
  );
}
function History({ uid }: { uid: number }) {
  const [hist, show] = useState<{
      answers: { day: string; mode: string; passed: number }[];
      choices: {
        id: number;
        stem: string;
        options: string[];
        answer: number[];
      }[];
    }>(),
    [msg, set] = useState("");
  function refresh() {
    api<NonNullable<typeof hist>>("questions/" + uid + "/history")
      .then(show)
      .catch((e) => set(e.message));
  }
  useEffect(refresh, [uid]);
  return (
    <>
      <p>{msg}</p>
      {hist?.choices.map((c) => (
        <details key={c.id}>
          <summary>{inlineCode(c.stem)}</summary>
          {c.options.map((o, i) => (
            <p key={i}>
              {c.answer.includes(i) ? "✓ " : ""}
              {o}
            </p>
          ))}
          <button
            className="ghost"
            onClick={() =>
              api("mcq/" + c.id + "/retire", {})
                .then(refresh)
                .catch((e) => set(e.message))
            }
          >
            标记有误并停用
          </button>
        </details>
      ))}
      <details>
        <summary>最近作答</summary>
        {hist?.answers.map((a, i) => (
          <p key={i}>
            {a.day} ·{" "}
            {(
              {
                text: "自己回答",
                points: "要点多选",
                mcq: "离线选择题",
                self: "翻面自评",
              } as Record<string, string>
            )[a.mode] || a.mode}{" "}
            · {a.passed ? "通过" : "未通过"}
          </p>
        ))}
      </details>
    </>
  );
}
