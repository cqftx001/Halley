import { inlineCode } from "./inlineCode";
import { topicLabel } from "./topic";
import { Voice } from "./Voice";
import { appendTranscript, initialMode, togglePoint } from "./answer";
import { PointReview, type PointSet } from "./PointReview";
import { useEffect, useState } from "react";
import { api, labels, type Card } from "./api";
import { Answer, Sources } from "./Library";
export type Session = {
  sid: number;
  kind: string;
  goal: number;
  done: number;
  total: number;
  answered: number;
  correct: number;
  item: Card | null;
  turn: number;
  retry: boolean;
  point_review?: PointSet;
  mcq: null | { type: string; stem: string; options: string[] };
};
type Result = {
  passed: boolean;
  note: string;
  comment: string;
  score?: number;
  points?: { verdict: string; evidence: string }[];
  errors?: string[];
  answer?: number[];
  explanations?: string[];
};
export function Exercise({
  session: s,
  next,
  reload,
}: {
  session: Session;
  next: () => void;
  reload: () => void;
}) {
  const q = s.item;
  const [review, setReview] = useState<PointSet | undefined>(s.point_review);
  const [selected, select] = useState<number[]>([]);
  const [listening, setListening] = useState(false);
  const [mode, change] = useState(
      initialMode(
        s.kind === "sweep",
        q?.stage || 0,
        !!q?.points.length,
        !!s.mcq,
        !!s.point_review,
      ),
    ),
    [flipped, flip] = useState(false),
    [answer, write] = useState(""),
    [result, setResult] = useState<Result>(),
    [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [choice, pick] = useState<number[]>([]);
  const locked = busy || listening;
  function switchMode(m: string) {
    if (
      locked ||
      result ||
      flipped ||
      s.kind === "sweep" ||
      (m === "mcq" && !s.mcq) ||
      (m === "points" && !q?.points.length)
    )
      return;
    fail("");
    change(m);
  }
  // 切换作答方式不算查看要点，只有主动显示才会影响本轮计分。
  async function revealPoints() {
    if (
      locked ||
      result ||
      flipped ||
      !q?.points.length ||
      (s.kind === "sweep" && s.mcq)
    )
      return;
    change("points");
    fail("");
    if (review) return;
    wait(true);
    try {
      setReview(await api<PointSet>("turns/" + s.turn + "/points", {}));
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  async function send(
    value: string,
    choices = mode === "points" ? selected : mode === "mcq" ? choice : [],
  ) {
    if (
      locked ||
      result ||
      (mode === "text" && (!value.trim() || !q?.points.length))
    )
      return;
    wait(true);
    fail("");
    try {
      setResult(
        await api<Result>("attempts", {
          turn: s.turn,
          mode,
          answer: value,
          choices,
        }),
      );
      reload();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  function choose(i: number) {
    if (!s.mcq || busy || result) return;
    if (s.mcq.type === "single") {
      pick([i]);
      send("", [i]);
    } else
      pick(choice.includes(i) ? choice.filter((n) => n !== i) : [...choice, i]);
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (!q || e.repeat || locked || e.isComposing) return;
      if (result) {
        if (e.key === "ArrowRight") next();
        return;
      }
      if (e.target instanceof HTMLTextAreaElement) {
        if (mode === "text" && e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
          e.preventDefault();
          send(answer);
        }
        return;
      }
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key.toLowerCase() === "p") {
        revealPoints();
        return;
      }
      if (e.key === " " && mode === "self" && s.kind !== "sweep") {
        e.preventDefault();
        flip(true);
      }
      const shortcut: Record<string, string> = {
        s: "self",
        m: "mcq",
        t: "text",
      };
      if (shortcut[e.key]) switchMode(shortcut[e.key]);
      if (mode === "points" && review) {
        if (/^[1-9]$/.test(e.key) && +e.key <= review.options.length) {
          e.preventDefault();
          select((prev) => togglePoint(prev, +e.key - 1));
        }
        if (
          e.key === "Enter" &&
          selected.length &&
          !(e.target instanceof HTMLButtonElement)
        ) {
          e.preventDefault();
          send("");
        }
      }
      if (mode === "mcq") {
        if (/^[1-4]$/.test(e.key)) {
          e.preventDefault();
          choose(+e.key - 1);
        }
        if (e.key === "Enter" && choice.length) {
          e.preventDefault();
          send("");
        }
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  if (!q)
    return (
      <section className="finish">
        <h2>本组练习已完成</h2>
        <p>
          已答 {s.answered} 次，答对 {s.correct} 次，含补练。
        </p>
        <a className="button" href="#/">
          回到今日
        </a>
      </section>
    );
  const m = s.mcq;
  return (
    <section className="practice">
      <div className="between">
        <b>
          {q.id}　·　{labels[q.tier]}　·　来源频次 {q.freq}
        </b>
        <span>
          {s.answered + 1} / {s.total}
        </span>
      </div>
      <progress value={s.answered} max={s.total} />
      <p>
        {topicLabel(q.topic)}　阶段 {q.stage} {s.retry && " · 组末补练"}
        {q.planned && " · 只能讲设计"}
      </p>
      {q.warning && <p>{q.warning}</p>}
      <h2>{inlineCode(q.title)}</h2>
      {!result && !flipped && s.kind !== "sweep" && (
        <div className="tabs" role="group" aria-label="回答方式">
          {(
            [
              ["text", "自己回答", "T"],
              ["points", "要点多选", ""],
              ["mcq", "离线选择题", "M"],
              ["self", "翻面自评", "S"],
            ] as const
          )
            .filter(([k]) => k !== "mcq" || !!m)
            .map(([k, v, key]) => (
              <button
                key={k}
                disabled={locked || (k === "points" && !q.points.length)}
                aria-pressed={mode === k}
                className={mode === k ? "" : "ghost"}
                onClick={(e) => {
                  e.currentTarget.blur();
                  switchMode(k);
                }}
              >
                {v} {key && <kbd>{key}</kbd>}
              </button>
            ))}
        </div>
      )}
      {review && mode === "text" && !result && (
        <p>已查看要点，可以继续练习表达，本轮按识别练习记录。</p>
      )}
      {mode === "points" && !review && !result && (
        <div className="row">
          <button
            disabled={locked}
            onClick={revealPoints}
            aria-keyshortcuts="P"
          >
            {busy ? "正在加载…" : "显示要点"} <kbd>P</kbd>
          </button>
          <small>显示后，本轮按识别练习计分。</small>
        </div>
      )}
      {mode === "points" && review && (
        <PointReview
          review={review}
          selected={selected}
          correct={result?.answer}
          disabled={locked}
          toggle={(i) => select((prev) => togglePoint(prev, i))}
          submit={() => send("")}
        />
      )}
      {q.stage >= 3 && mode !== "text" && !result && (
        <p>阶段 3 起需在查看要点前自己回答并通过，才能升级。</p>
      )}
      {error && <p className="bad">{error}</p>}
      {mode === "mcq" && m && (
        <>
          <h3>
            {m.type === "single" ? "单选" : "多选"} · {inlineCode(m.stem)}
          </h3>
          {m.options.map((text, i) => (
            <button
              key={i}
              disabled={busy || !!result}
              className={
                "option " +
                (result?.answer?.includes(i)
                  ? "right"
                  : choice.includes(i)
                    ? "chosen"
                    : "")
              }
              onClick={() => choose(i)}
            >
              {i + 1}　{text}
              {result && (
                <small>
                  {result.answer?.includes(i) ? "✓ " : " "}
                  {result.explanations?.[i]}
                </small>
              )}
            </button>
          ))}
          {!result && m.type === "multiple" && (
            <button disabled={!choice.length || busy} onClick={() => send("")}>
              提交选择
            </button>
          )}
        </>
      )}
      {!result && mode === "text" && (
        <>
          <textarea
            aria-label="我的回答"
            disabled={busy}
            placeholder="先想一想，用自己的话回答。可打字或使用下方语音输入。"
            value={answer}
            onChange={(e) => write(e.target.value)}
          />
          <Voice
            append={(text) => write((prev) => appendTranscript(prev, text))}
            onBusy={setListening}
            disabled={busy}
          />
          <div className="row">
            <button
              disabled={locked || !answer.trim() || !q.points.length}
              onClick={() => send(answer)}
            >
              {busy ? "处理中…" : "提交判分　⌘ ↵"}
            </button>
            <button
              className="ghost"
              disabled={locked}
              onClick={() => {
                switchMode("self");
                flip(true);
              }}
            >
              改用自评
            </button>
          </div>
          {!q.points.length && <p>这道题没有得分点，请使用自评。</p>}
        </>
      )}
      {!result && mode === "self" && !flipped && s.kind !== "sweep" && (
        <button onClick={() => flip(true)}>翻面查看答案　␣</button>
      )}
      {result && mode === "text" && (
        <details>
          <summary>我的回答</summary>
          <div className="prose">{answer}</div>
        </details>
      )}
      {(flipped || result) && (
        <Answer
          q={q}
          marks={result?.points?.map((p) =>
            p.verdict === "hit" ? "✅" : p.verdict === "partial" ? "🟡" : "❌",
          )}
        />
      )}
      {flipped && !result && (
        <div className="row">
          {["不会", "模糊", "会"].map((v) => (
            <button
              disabled={busy}
              key={v}
              className={v === "会" ? "" : "ghost"}
              onClick={() => send(v)}
            >
              {v}
            </button>
          ))}
        </div>
      )}
      {result && (
        <>
          <h3>
            {result.passed
              ? mode === "points" && !review?.quiz
                ? "自查完成"
                : "已通过"
              : "还需复习"}
            　{result.score != null && Math.round(result.score * 100) + "%"}
          </h3>
          <p>
            {result.comment} · {result.note}
          </p>
          {result.errors?.map((e, i) => (
            <p className="bad" key={i}>
              {e}
            </p>
          ))}
        </>
      )}
      <Sources q={q} />
      {result && <button onClick={next}>下一题　→</button>}
    </section>
  );
}
