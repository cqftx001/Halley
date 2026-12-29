import { useEffect, useRef, useState } from "react";
import { api, type Settings } from "./api";
import { Voice, type Transcript } from "./Voice";

type Sample = {
  number: number;
  title: string;
  expected: boolean | null;
  point_count: number;
  answer_chars: number;
  passed: boolean | null;
  score: number | null;
  attempts: string[];
  message: string;
  duration_ms: number;
  model: string;
  timeout: number;
  threshold: number;
};
const lengths = [30, 60, 90];
const duration = (ms: number) => (ms / 1000).toFixed(2) + " 秒";
const verdict = (v: boolean) => (v ? "通过" : "未通过");
const terminal = ["unavailable", "missing_model", "http_error"];

function saveReport(rows: Sample[], clips: Record<number, Transcript>) {
  const voice = lengths
    .filter((n) => clips[n])
    .map((n) => ({
      target_seconds: n,
      audio_ms: clips[n].audio_ms,
      asr_route: clips[n].asr_route,
      duration_ms: clips[n].duration_ms,
      characters: Array.from(clips[n].text).length,
    }));
  const url = URL.createObjectURL(
    new Blob([JSON.stringify({ grading: rows, voice }, null, 2)], {
      type: "application/json",
    }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = "Halley-本机实测.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function Diagnostics({
  config,
  draft,
}: {
  config: Settings;
  draft: Settings;
}) {
  const [rows, setRows] = useState<Sample[]>([]),
    [progress, setProgress] = useState(0),
    [notice, notify] = useState("");
  const [clips, setClips] = useState<Record<number, Transcript>>({}),
    [target, select] = useState(30),
    [busy, capture] = useState(false);
  const [counts, setCounts] = useState<{ fixed: number; library: number }>();
  const cancel = useRef(false);
  useEffect(() => {
    api<{ fixed: number; library: number }>("diagnostics/samples")
      .then(setCounts)
      .catch((e) => notify(e.message));
  }, []);
  const total = counts ? counts.fixed + counts.library : 0;
  useEffect(
    () => () => {
      cancel.current = true;
    },
    [],
  );
  const changed =
    config.model !== draft.model ||
    config.timeout !== draft.timeout ||
    config.threshold !== draft.threshold;
  const valid = rows.filter((r) => r.passed !== null);
  const labeled = valid.filter((r) => r.expected !== null);
  const matches = labeled.filter((r) => r.passed === r.expected).length;
  const first = rows[0];
  async function run() {
    cancel.current = false;
    setRows([]);
    notify("");
    try {
      for (let i = 1; i <= total; i++) {
        setProgress(i);
        const r = await api<Sample>("diagnostics/grade/" + i, {});
        if (
          r.model !== config.model ||
          r.timeout !== config.timeout ||
          r.threshold !== config.threshold
        ) {
          notify("已保存的设置有变化，本次测试已停止，请刷新后重试。");
          break;
        }
        setRows((prev) => [...prev, r]);
        if (cancel.current) {
          notify("已停止，保留本次已完成的结果。");
          break;
        }
        if (terminal.includes(r.attempts[r.attempts.length - 1])) {
          notify("测试已停止，请检查本机模型后重试。");
          break;
        }
      }
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setProgress(0);
    }
  }
  return (
    <section className="diagnostics">
      <h2>本机模型实测</h2>
      <p>
        5 道固定样题用于核对判分，另从本地题库只读抽取最多 3
        道五得分点题，用原题短答测耗时。测试不写入学习记录。
      </p>
      <h3>文字判分</h3>
      <small>
        {config.model || "尚未选择本地模型"} · 超时 {config.timeout} 秒 ·
        通过阈值 {config.threshold}
      </small>
      {changed && <small>判分设置有改动，请先保存。</small>}
      <div className="row">
        <button
          type="button"
          disabled={
            !counts || busy || !!progress || changed || !config.model.trim()
          }
          onClick={run}
        >
          {progress
            ? "正在判第 " + progress + " / " + total + " 题…"
            : counts
              ? "测试 " + total + " 道样题"
              : "读取样题…"}
        </button>
        {!!progress && (
          <button
            type="button"
            className="ghost"
            onClick={() => {
              cancel.current = true;
              notify("等待当前题完成…");
            }}
          >
            本题后停止
          </button>
        )}
      </div>
      {first && (
        <>
          <p className="row">
            {first.model} · 有效结果 {valid.length}/{rows.length}{" "}
            {labeled.length > 0 &&
              " · 固定样题与预期一致 " + matches + "/" + labeled.length}
          </p>
          <small>
            首题可能包含模型加载时间。耗时含格式重试，连接失败不计为评分。
          </small>
          {rows.map((r) => (
            <div className="stat-line between" key={r.number}>
              <div>
                <b>
                  {r.number}　{r.title}
                </b>
                <small>
                  {r.expected === null
                    ? "仅测耗时"
                    : "预期" + verdict(r.expected)}{" "}
                  · {r.point_count} 个得分点 · {r.answer_chars} 字 ·{" "}
                  {r.passed === null
                    ? r.message
                    : "实际" +
                      verdict(r.passed) +
                      " · 得分 " +
                      Math.round((r.score ?? 0) * 100) +
                      "%"}
                  {r.attempts.length > 1 ? " · 已重试一次" : ""}
                </small>
              </div>
              <strong
                className={
                  r.passed === null ||
                  (r.expected !== null && r.passed !== r.expected)
                    ? "bad"
                    : ""
                }
              >
                {r.passed === null ? "无评分" : duration(r.duration_ms)}
              </strong>
            </div>
          ))}
        </>
      )}
      <p role="status">{notice}</p>

      <div className="stat-line">
        <h3>语音转写</h3>
        {draft.asr_mode !== config.asr_mode && (
          <small>请先保存语音设备设置。</small>
        )}
        <small>
          选一段时长，用自己的话回答一道题。转写后核对术语和数字，录音会自动清理。
        </small>
        <div className="row">
          {lengths.map((n) => (
            <button
              disabled={busy || !!progress}
              type="button"
              key={n}
              aria-pressed={target === n}
              className={target === n ? "" : "ghost"}
              onClick={() => select(n)}
            >
              {n} 秒{clips[n] ? " ✓" : ""}
            </button>
          ))}
        </div>
        <Voice
          key={target}
          limit={target}
          disabled={!!progress || draft.asr_mode !== config.asr_mode}
          onBusy={capture}
          append={(_, clip) =>
            setClips((prev) => ({ ...prev, [target]: clip }))
          }
        />
        {lengths.map(
          (n) =>
            clips[n] && (
              <details key={n} open={n === target}>
                <summary>
                  {n} 秒组　实录 {duration(clips[n].audio_ms)} · 转写用时{" "}
                  {duration(clips[n].duration_ms)} ·{" "}
                  {
                    {
                      auto: "GPU 优先",
                      cpu: "仅 CPU",
                      cpu_fallback: "已回退 CPU",
                    }[clips[n].asr_route]
                  }
                </summary>
                <p className="prose">{clips[n].text}</p>
              </details>
            ),
        )}
      </div>
      {(first || Object.keys(clips).length > 0) && (
        <div className="row">
          <button
            type="button"
            className="ghost"
            disabled={busy || !!progress}
            onClick={() => saveReport(rows, clips)}
          >
            下载实测摘要
          </button>
          <small>摘要不含录音和转写原文。</small>
        </div>
      )}
    </section>
  );
}
