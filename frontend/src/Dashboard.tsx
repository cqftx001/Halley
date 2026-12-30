import { Diagnostics } from "./Diagnostics";
import { WeakTopics } from "./Stats";
import { useState, useEffect } from "react";
import { api, labels, tiers, type Props, type Settings } from "./api";
import { calendar, canPractice, nextTier, type Today } from "./study";
export function Orbit() {
  return (
    <svg className="orbit" viewBox="0 0 400 280" aria-hidden="true">
      <defs>
        <pattern id="dots" width="17" height="17" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r=".9" fill="#609784" opacity=".38" />
        </pattern>
      </defs>
      <circle cx="211" cy="146" r="126" fill="url(#dots)" />
      <g fill="none" stroke="#75aa94" strokeWidth="1.3">
        <ellipse
          cx="204"
          cy="147"
          rx="184"
          ry="59"
          transform="rotate(-22 204 147)"
        />
        <circle cx="212" cy="143" r="109" strokeDasharray="3 6" />
      </g>
      <g transform="rotate(14 220 140)">
        <rect x="149" y="73" width="145" height="159" rx="15" fill="#2a6754" />
      </g>
      <g transform="rotate(4 215 139)">
        <rect
          x="139"
          y="63"
          width="145"
          height="164"
          rx="15"
          stroke="#296650"
          strokeWidth="2"
          fill="#b3d8c6"
        />
      </g>
      <g transform="rotate(-10 197 136)">
        <rect
          x="118"
          y="49"
          width="148"
          height="170"
          rx="15"
          fill="#fffef6"
          stroke="#296650"
          strokeWidth="2.5"
        />
        <path
          d="M143 79h31"
          stroke="#82ad96"
          strokeWidth="6"
          strokeLinecap="round"
        />
        <path
          d="M143 174h93M143 191h65"
          stroke="#b3cabb"
          strokeWidth="6"
          strokeLinecap="round"
        />
        <path
          d="M192 91Q196 119 224 124Q196 128 192 155Q188 128 160 124Q188 119 192 91"
          fill="#28745a"
        />
        <path
          d="M220 87v19m-10-10h20"
          stroke="#ea8750"
          strokeWidth="4"
          strokeLinecap="round"
        />
      </g>
      <circle cx="332" cy="64" r="10" fill="#ed8a50" />
      <circle cx="87" cy="221" r="6" fill="#30785b" />
      <path
        d="M70 89v22m-11-11h22M326 191v26m-13-13h26"
        stroke="#2f7459"
        strokeWidth="3"
        strokeLinecap="round"
      />
    </svg>
  );
}
export function Home({
  today: t,
  begin,
  cards,
  config,
  notify,
  reload,
}: Props & { today: Today; begin: (kind: string, ids?: number[]) => void }) {
  const empty = !cards.length,
    finished = t.started && t.total === t.answered,
    next = nextTier(cards, config);
  const active = cards.filter(
    (q) => canPractice(q) && (!q.project || config.projects),
  );
  async function extend() {
    try {
      await api(
        "settings",
        { ...config, tiers: [...config.tiers, next] },
        "PUT",
      );
      reload();
    } catch (e) {
      notify((e as Error).message);
    }
  }
  return (
    <>
      {next && (
        <section className="between">
          当前范围已经过完一遍
          <button onClick={extend}>加入{labels[next]}题</button>
        </section>
      )}
      <section className="hero">
        <div>
          <small>
            今日任务　 /　 {config.tiers.map((t) => labels[t]).join(" · ")}
          </small>
          <h2>
            {empty
              ? "从第一张卡片开始"
              : finished
                ? "今日任务已完成"
                : !t.goal
                  ? "今天没有待练题目"
                  : t.checked
                    ? "再练一遍错题"
                    : t.started
                      ? "继续今天的复习"
                      : "准备好复习了吗？"}
          </h2>
          <p>
            {empty
              ? "导入本地笔记或 JSON 题包，生成你的每日复习计划。"
              : t.goal
                ? "到期 " +
                  (t.goal - t.fresh) +
                  " 题　 ·　新题 " +
                  t.fresh +
                  " 道　 ·　已完成 " +
                  t.done +
                  " / " +
                  t.goal
                : "可以调整学习范围，或从题库挑选专项练习。"}
          </p>
          <div className="row">
            {empty ? (
              <a className="button" href="#/import">
                导入题库　→
              </a>
            ) : finished || !t.goal ? (
              <a className="button" href="#/practice">
                专项练习　→
              </a>
            ) : (
              <button onClick={() => begin("daily")}>
                {t.started ? "继续练习" : "开始今日任务"}　→
              </button>
            )}
            {empty ? (
              <a href="#/settings">设置题源</a>
            ) : t.sweep > 0 ? (
              <button className="ghost" onClick={() => begin("sweep")}>
                扫盲区 · {t.sweep} 题
              </button>
            ) : (
              <a href="#/bank">浏览题库</a>
            )}
          </div>
        </div>
        <Orbit />
      </section>
      <section className="numbers">
        {[
          ["今日进度", t.done, "/ " + t.goal + " 题"],
          ["连续打卡", t.streak, "天"],
          ["累计打卡", t.wins, "天"],
          [
            "已练题目",
            active.filter((q) => q.reps).length,
            "/ " + active.length + " 题",
          ],
        ].map(([k, n, u]) => (
          <div key={k}>
            <small>{k}</small>
            <b>{n}</b> {u}
          </div>
        ))}
      </section>
      {!empty && (
        <WeakTopics home groups={t.weak} start={(ids) => begin("drill", ids)} />
      )}
      <section>
        <div className="between">
          <h2>复习日历</h2>
          <small>过去 53 周</small>
        </div>
        <div className="heat">
          {calendar(t.day).map((date, i) => {
            const d = t.days[date];
            return (
              <div key={date} className="cell">
                {i % 7 === 0 && (
                  <small>
                    {+date.slice(8) <= 7 ? +date.slice(5, 7) + "月" : ""}
                  </small>
                )}
                <i
                  title={date + " · " + (d ? d.done + " / " + d.goal : "0 题")}
                  className={
                    date > t.day
                      ? "future"
                      : d?.done
                        ? d.done >= d.goal
                          ? "full"
                          : "some"
                        : ""
                  }
                  data-today={date === t.day}
                />
              </div>
            );
          })}
        </div>
        <div className="legend">
          <i />
          未练习
          <i className="some" />
          练习中
          <i className="full" />
          已打卡
        </div>
      </section>
    </>
  );
}
export function Preferences({ config, notify, reload }: Props) {
  const [local, setLocal] = useState({
    interview: !!config.interview,
    mynotes: !!config.mynotes,
  });
  const [speech, setSpeech] = useState<{
    model_path: string;
    vad_path: string | null;
    reason: string;
  }>();
  useEffect(() => {
    api<NonNullable<typeof speech>>("asr")
      .then(setSpeech)
      .catch((e) => notify(e.message));
  }, [notify]);
  const [models, found] = useState<string[]>([]);
  const [v, set] = useState(config),
    [intervals, edit] = useState(config.intervals.join(", "));
  async function save() {
    try {
      await api<Settings>(
        "settings",
        {
          ...v,
          interview: local.interview ? v.interview.trim() : "",
          mynotes: local.mynotes ? v.mynotes.trim() : "",
          intervals: intervals
            .split(/[,， ]+/)
            .filter(Boolean)
            .map(Number),
        },
        "PUT",
      );
      notify("设置已保存。已开始的今日任务保留原题单。");
      reload();
    } catch (e) {
      notify((e as Error).message);
    }
  }
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        save();
      }}
    >
      <section>
        <h2>学习计划</h2>
        <div className="row">
          {tiers.map((t) => (
            <label key={t}>
              <input
                type="checkbox"
                checked={v.tiers.includes(t)}
                onChange={(e) =>
                  set({
                    ...v,
                    tiers: e.target.checked
                      ? [...v.tiers, t]
                      : v.tiers.filter((x) => x !== t),
                  })
                }
              />{" "}
              {labels[t]}
            </label>
          ))}
          <label>
            <input
              type="checkbox"
              checked={v.projects}
              onChange={(e) => set({ ...v, projects: e.target.checked })}
            />{" "}
            包含项目题
          </label>
        </div>
        <div className="fields">
          {(
            [
              ["goal", "每日目标"],
              ["new_limit", "新题上限"],
              ["core", "核心频次下限"],
              ["common", "常考频次下限"],
              ["main", "高频知识点下限"],
              ["threshold", "判分通过阈值"],
              ["timeout", "判分超时（秒）"],
            ] as const
          ).map(([k, label]) => (
            <label key={k}>
              {label}
              <input
                required
                type="number"
                step={k === "threshold" ? 0.01 : 1}
                value={v[k]}
                onChange={(e) => set({ ...v, [k]: +e.target.value })}
              />
            </label>
          ))}
        </div>
        <label>
          六个阶段的复习间隔（天）
          <input value={intervals} onChange={(e) => edit(e.target.value)} />
        </label>
        <p>
          每日凌晨 4 点切换学习日，使用洛杉矶时间。修改频次阈值后自动重新分层。
        </p>
      </section>
      <section>
        <h2>题源设置</h2>
        <p>
          只在点击预览同步时访问 GitHub。私有仓库使用本机 Git
          凭据，请勿在地址中填写凭据。
        </p>
        {(
          [
            ["interview", "Interview.md"],
            ["mynotes", "myNotes"],
          ] as const
        ).map(([k, label]) => {
          const url = (k + "_url") as "interview_url" | "mynotes_url";
          const branch = (k + "_branch") as
            "interview_branch" | "mynotes_branch";
          return (
            <div key={k} className="source">
              <div className="between">
                <strong>{label}</strong>
                <label>
                  <input
                    type="checkbox"
                    checked={local[k]}
                    onChange={(e) =>
                      setLocal({ ...local, [k]: e.target.checked })
                    }
                  />{" "}
                  使用本地目录
                </label>
              </div>
              {local[k] ? (
                <label>
                  本地目录
                  <input
                    required
                    pattern=".*\S.*"
                    placeholder="填写仓库根目录，仅读取，不拉取"
                    value={v[k]}
                    onChange={(e) => set({ ...v, [k]: e.target.value })}
                  />
                </label>
              ) : (
                <div className="repoFields">
                  <label>
                    GitHub 仓库地址
                    <input
                      type="url"
                      autoComplete="off"
                      required
                      value={v[url]}
                      onChange={(e) => set({ ...v, [url]: e.target.value })}
                    />
                  </label>
                  <label>
                    分支
                    <input
                      required
                      value={v[branch]}
                      onChange={(e) => set({ ...v, [branch]: e.target.value })}
                    />
                  </label>
                </div>
              )}
            </div>
          );
        })}
      </section>
      <section>
        <h2>本地模型与备份</h2>
        <label>
          追问决策超时（秒）
          <input
            type="number"
            min={1}
            max={300}
            value={v.decision_timeout ?? ""}
            placeholder={"跟随判分 · " + v.timeout + " 秒"}
            onChange={(e) =>
              set({
                ...v,
                decision_timeout:
                  e.target.value === "" ? null : Number(e.target.value),
              })
            }
          />
        </label>
        <small>留空时跟随判分超时，也可单独设为 1 到 300 秒。</small>
        <label>
          语音转写设备
          <select
            value={v.asr_mode}
            onChange={(e) =>
              set({ ...v, asr_mode: e.target.value === "cpu" ? "cpu" : "auto" })
            }
          >
            <option value="auto">GPU 优先，失败回退 CPU</option>
            <option value="cpu">仅 CPU</option>
          </select>
        </label>
        <p>
          保存后从下一段录音开始生效。自动模式允许 Whisper 使用
          GPU，实际设备由本机运行环境决定。
        </p>
        {speech && (
          <div className="path">
            <div>Whisper · {speech.model_path}</div>
            <div>VAD · {speech.vad_path ?? "未启用"}</div>
            {speech.reason && <small>{speech.reason}</small>}
          </div>
        )}
        <label>
          Ollama 模型名称
          <input
            value={v.model}
            onChange={(e) => set({ ...v, model: e.target.value })}
          />
        </label>
        <div className="row">
          <button
            type="button"
            className="ghost"
            onClick={() =>
              api<string[]>("models")
                .then((ms) => {
                  found(ms);
                  notify(
                    ms.length
                      ? "连接成功，请选择模型后保存"
                      : "本机没有可用模型",
                  );
                })
                .catch((e) => notify(e.message))
            }
          >
            检测本地模型
          </button>
          {models.length > 0 && (
            <select
              aria-label="本地模型"
              value={v.model}
              onChange={(e) => set({ ...v, model: e.target.value })}
            >
              <option value="">请选择模型</option>
              {models.map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          )}
        </div>
        <p>判分只连接本机 127.0.0.1:11434。留空可使用自评和离线选择题。</p>
        <div className="row">
          <button disabled={!v.tiers.length}>保存设置</button>
          <button
            type="button"
            className="ghost"
            onClick={() =>
              api<{ file: string }>("backup", {})
                .then((r) => notify("已备份到 " + r.file))
                .catch((e) => notify(e.message))
            }
          >
            备份数据库
          </button>
        </div>
      </section>
      <Diagnostics config={config} draft={v} />
    </form>
  );
}
