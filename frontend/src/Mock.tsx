import { inlineCode } from "./inlineCode";
import { useEffect, useState, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { api, labels, tiers, type Tier, type Props } from "./api";
import { rate } from "./study";
import { topicLabel } from "./topic";
import { Voice } from "./Voice";
import { appendTranscript } from "./answer";

type HistoryRow = {
  number: number;
  sid: number;
  day: string;
  company: string;
  direction: string;
  count: number;
  finished: boolean;
};
type Round = {
  index: number;
  depth: number;
  id: string;
  topic: string;
  title: string;
  reference: string;
  points: string[];
  answer: string;
  rating: string | null;
  result: {
    score?: number;
    passed: boolean | null;
    comment: string;
    errors?: string[];
    points?: { verdict: "hit" | "miss" | "partial"; evidence: string }[];
    note?: string;
  };
  decision: { by: "rule" | "model"; reason: string; fallback_reason?: string };
};
type Review = { due: string; scheduled: number; skipped: number };
type Summary = {
  total: number;
  passed: number;
  graded: number;
  average: number | null;
  categories: Record<string, { total: number; passed: number }>;
  weak: string[];
  decisions: Record<string, number>;
  fallback_count: number;
  fallback_reasons: Record<string, number>;
  review: Review | null;
};
type Session = {
  sid: number;
  day: string;
  topics: string[];
  index: number;
  depth: number;
  history: Round[];
  notices: string[];
  remaining: number;
  elapsed: number;
  finished: boolean;
  current: { title: string; planned: boolean; gradable: boolean } | null;
  summary?: Summary;
};

function Setup({ config }: Props) {
  const go = useNavigate();
  const [company, setCompany] = useState("不限"),
    [direction, setDirection] = useState("混合"),
    [minutes, setMinutes] = useState(30),
    [projects, setProjects] = useState(config.projects),
    [scope, setScope] = useState<Tier[]>(["core", "common"]);
  const [rows, setRows] = useState<HistoryRow[]>(),
    [busy, setBusy] = useState(false),
    [error, fail] = useState("");
  useEffect(() => {
    api<HistoryRow[]>("mock")
      .then(setRows)
      .catch((e) => fail(e.message));
  }, []);
  async function begin() {
    setBusy(true);
    try {
      const s = await api<Session>("mock", {
        company,
        direction,
        minutes,
        projects,
        tiers: scope,
      });
      go("/mock/" + s.sid);
    } catch (e) {
      fail((e as Error).message);
      setBusy(false);
    }
  }
  const active = rows?.find((r) => !r.finished);
  return (
    <>
      {error && <p role="alert">{error}</p>}
      {active ? (
        <section className="between">
          <div>
            <h2>面试进行中</h2>
            <small>
              {active.company} · {active.direction} · 已答 {active.count}{" "}
              轮，计时仍在继续
            </small>
          </div>
          <a className="button" href={"#/mock/" + active.sid}>
            继续面试
          </a>
        </section>
      ) : (
        <section>
          <h2>准备一场面试</h2>
          <small>
            每个知识点抽一道主问题，最多追问两次。可打字或用本机语音输入。
          </small>
          <div className="row">
            <label>
              公司　
              <select
                value={company}
                onChange={(e) => setCompany(e.target.value)}
              >
                {["不限", "字节", "腾讯", "百度"].map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
            </label>
            <label>
              方向　
              <select
                value={direction}
                onChange={(e) => setDirection(e.target.value)}
              >
                {["混合", "后端", "Agent"].map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
            </label>
            <label>
              时长　
              <select
                value={minutes}
                onChange={(e) => setMinutes(+e.target.value)}
              >
                {[30, 45, 60].map((c) => (
                  <option key={c} value={c}>
                    {c} 分钟
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="row">
            {tiers.map((t) => (
              <label key={t}>
                <input
                  type="checkbox"
                  checked={scope.includes(t)}
                  onChange={(e) =>
                    setScope(
                      e.target.checked
                        ? [...scope, t]
                        : scope.filter((k) => k !== t),
                    )
                  }
                />{" "}
                {labels[t]}
              </label>
            ))}
            <label>
              <input
                type="checkbox"
                checked={projects}
                onChange={(e) => setProjects(e.target.checked)}
              />{" "}
              包含项目题
            </label>
          </div>
          {projects && (
            <small>
              项目约占 40%，依据字节、腾讯、百度的项目追问模式与简历考点选取。
            </small>
          )}
          <div className="row">
            <button disabled={busy || !rows || !scope.length} onClick={begin}>
              {busy ? "正在组卷…" : "开始面试"}
            </button>
            <small>
              预计 {Math.floor(minutes / 4)} 道主问题 · 排除近 7
              天已问题目，离开页面仍计时
            </small>
          </div>
        </section>
      )}
      {rows?.some((r) => r.finished) && (
        <section>
          <h2>最近面试</h2>
          {rows
            .filter((r) => r.finished)
            .map((r) => (
              <div className="between stat-line" key={r.sid}>
                <div>
                  {r.day}　{r.company} · {r.direction}
                  <small>
                    第 {r.number} 场 · 已答 {r.count} 轮
                  </small>
                </div>
                <a href={"#/mock/" + r.sid}>查看报告 →</a>
              </div>
            ))}
        </section>
      )}
    </>
  );
}
function duration(n: number) {
  return [Math.floor(n / 60), n % 60]
    .map((a) => String(a).padStart(2, "0"))
    .join(":");
}
function Turn({ r, report = false }: { r: Round; report?: boolean }) {
  const f = r.result,
    marks = f.points,
    missed = r.points.filter((_, i) => marks && marks[i]?.verdict !== "hit");
  return (
    <div className="turn">
      <small>
        第 {r.index + 1} 题　{r.depth ? "追问 " + r.depth : "主问题"} ·{" "}
        {topicLabel(r.topic)}
      </small>
      <b>{inlineCode(r.title)}</b>
      <div className="prose spoken">{r.answer || "未填写"}</div>
      <details open={!report}>
        <summary>
          {f.passed === null ? "仅练习" : f.passed ? "通过" : "未通过"}　
          {f.score !== undefined
            ? rate(f.score, 1)
            : r.rating
              ? "自评 · " + r.rating
              : ""}
          　查看点评
        </summary>
        <div className="answer">
          <h3>参考答案</h3>
          <div className="prose">{r.reference || "暂无参考答案"}</div>
          {r.points.map((p, i) => (
            <div key={i} className="point">
              {marks
                ? { hit: "✅", partial: "🟡", miss: "❌" }[marks[i].verdict]
                : "·"}{" "}
              {p}
              {marks?.[i].evidence && <small>依据　{marks[i].evidence}</small>}
            </div>
          ))}
        </div>
        <p>{f.comment}</p>
        {f.errors?.map((v, i) => (
          <p key={i} className="miss">
            {v}
          </p>
        ))}
        {!!missed.length && <p className="miss">待补充　{missed.join("、")}</p>}
        <small>{f.note}</small>
        <small>
          {r.decision.by === "model" ? "本机模型" : "规则"} ·{" "}
          {r.decision.fallback_reason &&
            r.decision.fallback_reason + "，已回退 · "}
          {r.decision.reason}
        </small>
      </details>
    </div>
  );
}

function Report({
  s,
  summary,
  reload,
}: {
  s: Session;
  summary: Summary;
  reload: () => void;
}) {
  const [review, set] = useState(summary.review),
    [message, notify] = useState(""),
    [pending, busy] = useState(false);
  async function action(kind: string) {
    busy(true);
    try {
      const url = "mock/" + s.sid + "/";
      if (kind === "review") {
        set(await api<Review>(url + kind, {}));
        reload();
      } else
        notify(
          "已导出至 " + (await api<{ file: string }>(url + kind, {})).file,
        );
    } catch (e) {
      notify((e as Error).message);
    } finally {
      busy(false);
    }
  }
  return (
    <>
      <div className="between">
        <h2>{s.day} · 面试报告</h2>
        <a href="#/mock">返回面试列表</a>
      </div>
      <section className="numbers">
        {[
          ["作答轮数", s.history.length],
          ["通过 / 有结果", summary.passed + " / " + summary.total],
          [
            "模型平均得分",
            summary.average === null ? "—" : rate(summary.average, 1),
          ],
          ["用时", duration(s.elapsed)],
        ].map(([name, v]) => (
          <div key={name}>
            <small>{name}</small>
            <b>{v}</b>
          </div>
        ))}
      </section>
      <section>
        <h2>分类通过率</h2>
        <small>
          含自评，仅练习的轮次不计入。平均得分仅统计模型判分的 {summary.graded}{" "}
          轮。
        </small>
        {Object.entries(summary.categories).map(([name, c]) => (
          <div key={name} className="stat-line">
            <div className="between">
              {name}
              <b>
                {c.passed}/{c.total}　{rate(c.passed, c.total)}
              </b>
            </div>
            <div className="stack">
              <i className="lv3" style={{ width: rate(c.passed, c.total) }} />
            </div>
          </div>
        ))}
        {summary.weak.length > 0 && (
          <p className="row">
            待加强　{summary.weak.map(topicLabel).join("、")}
          </p>
        )}
        <div className="row">
          {summary.total > summary.passed && !review && (
            <button disabled={pending} onClick={() => action("review")}>
              没通过的题明天复习
            </button>
          )}
          <button
            className="ghost"
            disabled={pending || !s.history.length}
            onClick={() => action("export")}
          >
            导出中文 Markdown
          </button>
        </div>
        {review && (
          <p>
            已安排 {review.scheduled} 题在 {review.due}{" "}
            复习，跳过已到期、已更新或又练过的 {review.skipped} 题。
          </p>
        )}
        {message && (
          <p className="path" role="status">
            {message}
          </p>
        )}
      </section>
      <section>
        <h2>逐题复盘</h2>
        <small>
          决策记录　模型 {summary.decisions.model || 0} 次 · 规则{" "}
          {summary.decisions.rule || 0} 次，其中模型失败回退{" "}
          {summary.fallback_count} 次
        </small>
        {Object.entries(summary.fallback_reasons).map(([why, n]) => (
          <small key={why}>
            {why} · {n} 次
          </small>
        ))}
        {s.history.map((r, i) => (
          <Turn key={i} r={r} report />
        ))}
      </section>
    </>
  );
}
function Room({ id, reload }: { id: string; reload: () => void }) {
  const url = "mock/" + id;
  const [s, set] = useState<Session>(),
    [left, time] = useState(0),
    [error, fail] = useState(""),
    [draft, edit] = useState(""),
    [busy, pending] = useState(false),
    [recording, capture] = useState(false);
  const prompt = useRef<HTMLDivElement>(null);
  const [confirm, ask] = useState(false);
  async function refresh(value?: Session) {
    const data = value || (await api<Session>(url));
    if (data.finished) {
      set(await api<Session>(url + "/report"));
      reload();
    } else {
      time(data.remaining);
      set(data);
    }
  }
  useEffect(() => {
    refresh().catch((e) => fail(e.message));
  }, [url]);
  useEffect(() => {
    if (!s || s.finished) return;
    if (s.history.length) prompt.current?.scrollIntoView?.({ block: "center" });
    const end = Date.now() + s.remaining * 1000;
    const ticker = window.setInterval(
      () => time(Math.max(0, Math.ceil((end - Date.now()) / 1000))),
      500,
    );
    return () => clearInterval(ticker);
  }, [s]);
  useEffect(() => {
    if (s && !s.finished && !busy && left === 0)
      refresh().catch((e) => fail(e.message));
  }, [s, left, busy]);
  async function submit(rating?: string, end = false) {
    if (!s || busy || recording || (!end && !left)) return;
    pending(true);
    fail("");
    try {
      const result = await api<Session>(
        url + (end ? "/end" : "/answer"),
        end ? {} : { step: s.history.length, answer: draft, rating },
      );
      await refresh(result);
      edit("");
      ask(false);
      if (!result.finished) reload();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      pending(false);
    }
  }
  if (!s) return <p>{error || "正在读取面试记录…"}</p>;
  if (s.summary) return <Report s={s} summary={s.summary} reload={reload} />;
  const q = s.current;
  if (!q) return null;
  const disabled = busy || recording || !left;
  return (
    <>
      <section className="between timer">
        <b>
          剩余 {duration(left)}　·　主问题 {s.index + 1} / {s.topics.length}
        </b>
        {confirm ? (
          <div>
            <button className="ghost" onClick={() => ask(false)}>
              继续作答
            </button>{" "}
            <button disabled={disabled} onClick={() => submit(undefined, true)}>
              确认结束
            </button>
          </div>
        ) : (
          <button
            className="ghost"
            disabled={disabled}
            onClick={() => ask(true)}
          >
            提前结束
          </button>
        )}
      </section>
      <div className="mock-grid">
        <section>
          {s.notices.map((n) => (
            <small key={n}>{n}</small>
          ))}
          {s.history.map((r, i) => (
            <Turn key={i} r={r} />
          ))}
          <div ref={prompt} className="turn">
            <small>
              {topicLabel(s.topics[s.index])} ·{" "}
              {s.depth ? "追问 " + s.depth : "主问题"}
              {q.planned ? " · 计划中" : ""}
            </small>
            <h2>{inlineCode(q.title)}</h2>
            <textarea
              aria-label="我的回答"
              maxLength={16000}
              placeholder="用自己的话回答，也可以点下方录音…"
              value={draft}
              disabled={busy || !left}
              onChange={(e) => edit(e.target.value)}
              onKeyDown={(e) => {
                if (
                  (e.metaKey || e.ctrlKey) &&
                  e.key === "Enter" &&
                  draft.trim() &&
                  !e.nativeEvent.isComposing
                )
                  submit();
              }}
            />
            <div className="row">
              <button
                disabled={disabled || !draft.trim()}
                onClick={() => submit()}
              >
                {busy ? "处理中…" : q.gradable ? "提交判分" : "记录回答"}
              </button>
              <Voice
                key={s.history.length}
                disabled={busy || !left}
                append={(v) => edit((d) => appendTranscript(d, v))}
                onBusy={capture}
              />
            </div>
            {error && (
              <p role="alert" className="miss">
                {error}
              </p>
            )}
            {q.gradable ? (
              <div className="row">
                <small>或直接自评</small>
                {["会", "模糊", "不会"].map((r) => (
                  <button
                    key={r}
                    className="ghost"
                    disabled={disabled}
                    onClick={() => submit(r)}
                  >
                    {r}
                  </button>
                ))}
              </div>
            ) : (
              <small>本题缺少独立得分点，只练习，不计分。</small>
            )}
          </div>
        </section>
        <aside>
          <h2>面试题单</h2>
          {s.topics.map((t, i) => (
            <div key={i} className={i === s.index ? "now" : ""}>
              {i < s.index ? "✓" : i + 1}　{topicLabel(t)}
            </div>
          ))}
        </aside>
      </div>
    </>
  );
}
export function Mock({ id, ...props }: Props & { id?: string }) {
  return id ? (
    <Room key={id} id={id} reload={props.reload} />
  ) : (
    <Setup {...props} />
  );
}
