import { useEffect, useRef, useState } from "react";
import { api } from "./api";

type Phase = "idle" | "permission" | "recording" | "transcribing";
type Capture = {
  stream?: MediaStream;
  recorder?: MediaRecorder;
  clock?: number;
  abort: AbortController;
};

function release(c: Capture) {
  window.clearInterval(c.clock);
  c.stream?.getTracks().forEach((t) => t.stop());
}
function cancel(c: Capture) {
  c.abort.abort();
  if (c.recorder && c.recorder.state !== "inactive") c.recorder.stop();
  release(c);
}

export type Transcript = {
  text: string;
  duration_ms: number;
  audio_ms: number;
  asr_route: "auto" | "cpu" | "cpu_fallback";
};

export function Voice({
  append,
  onBusy,
  disabled,
  limit = 120,
}: {
  limit?: number;
  append: (text: string, result: Transcript) => void;
  onBusy: (v: boolean) => void;
  disabled: boolean;
}) {
  const active = useRef<Capture | null>(null);
  const [phase, set] = useState<Phase>("idle"),
    [elapsed, time] = useState(0),
    [error, fail] = useState("");
  useEffect(() => {
    function leave() {
      if (active.current) stopCapture();
    }
    window.addEventListener("pagehide", leave);
    return () => {
      window.removeEventListener("pagehide", leave);
      if (active.current) cancel(active.current);
      active.current = null;
    };
  }, []);
  function finish(c: Capture) {
    if (active.current !== c) return;
    active.current = null;
    release(c);
    set("idle");
    onBusy(false);
  }
  function stopCapture() {
    const c = active.current;
    if (c) {
      cancel(c);
      finish(c);
    }
  }
  async function start() {
    if (disabled || active.current) return;
    fail("");
    if (
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      fail("当前浏览器不支持录音，可直接打字。");
      return;
    }
    const c: Capture = { abort: new AbortController() };
    active.current = c;
    set("permission");
    onBusy(true);
    try {
      const status = await api<{ ready: boolean; reason: string }>("asr");
      if (active.current !== c) return;
      if (!status.ready) throw Error(status.reason);
      c.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (active.current !== c) {
        release(c);
        return;
      }
      const rec = (c.recorder = new MediaRecorder(c.stream));
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => {
        if (e.data.size) chunks.push(e.data);
      };
      rec.onerror = () => {
        if (active.current === c) {
          fail("录音中断，已有回答已保留。");
          stopCapture();
        }
      };
      rec.onstop = async () => {
        release(c);
        if (active.current !== c || c.abort.signal.aborted) return;
        set("transcribing");
        try {
          const form = new FormData();
          form.append(
            "audio",
            new Blob(chunks, { type: rec.mimeType }),
            "recording",
          );
          const response = await fetch("/api/asr", {
            method: "POST",
            body: form,
            signal: c.abort.signal,
          });
          const result = await response.json();
          if (!response.ok || !result.text)
            throw Error(
              typeof result.detail === "string"
                ? result.detail
                : "未识别到语音，请重试。",
            );
          if (active.current === c) append(result.text, result);
        } catch (e) {
          if (active.current === c) fail((e as Error).message);
        } finally {
          finish(c);
        }
      };
      rec.start();
      time(0);
      set("recording");
      const started = Date.now();
      c.clock = window.setInterval(() => {
        const seconds = Math.floor((Date.now() - started) / 1000);
        time(seconds);
        if (seconds >= limit && rec.state === "recording") rec.stop();
      }, 250);
    } catch (e) {
      if (active.current !== c) return;
      fail(
        e instanceof DOMException
          ? "无法使用麦克风，请检查浏览器权限或继续打字。"
          : (e as Error).message,
      );
      finish(c);
    }
  }
  return (
    <div className="voice">
      <div className="row">
        {phase === "idle" && (
          <button
            className="ghost mic"
            type="button"
            onClick={start}
            disabled={disabled}
          >
            <svg
              width="17"
              height="17"
              viewBox="0 0 24 24"
              stroke="currentColor"
              fill="none"
              strokeWidth="2"
            >
              <rect x="9" y="2" width="6" height="13" rx="3" />
              <path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3M8 22h8" />
            </svg>
            {limit === 120 ? "语音输入" : "开始录音"}
          </button>
        )}
        {phase === "recording" && (
          <button
            type="button"
            onClick={() => {
              const rec = active.current?.recorder;
              if (rec?.state === "recording") rec.stop();
            }}
          >
            停止并转写 · {elapsed}s
          </button>
        )}
        <small role="status">
          {
            {
              idle:
                limit === 120
                  ? "可直接打字，语音会追加到文末"
                  : limit + " 秒后自动停止，可提前结束",
              permission: "正在准备麦克风…",
              recording: "录音中，最多 " + limit + " 秒",
              transcribing: "正在本机转写…",
            }[phase]
          }
        </small>
        {phase !== "idle" && (
          <button type="button" className="ghost" onClick={stopCapture}>
            取消
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="bad">
          {error}
        </p>
      )}
    </div>
  );
}
