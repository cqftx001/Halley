import { onDismiss } from "./shortcuts";
import { Mock } from "./Mock";
import { Stats } from "./Stats";
import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  HashRouter,
  NavLink,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { api, type Settings, type Card } from "./api";
import { Home, Preferences } from "./Dashboard";
import { Exercise, type Session } from "./Exercise";
import { Bank, ImportPage, Packs } from "./Library";
import type { Today } from "./study";
import "./style.css";
const nav = [
  ["/", "今日复习", "M3 10 12 3l9 7v10H3z M9 20v-7h6v7"],
  ["/practice", "专项练习", "M4 8h16v13H4z M6 5h12M8 2h8 M9 14l2 2 5-5"],
  ["/mock", "模拟面试", "M3 4h18v13H9l-6 4z M7 9h10 M7 13h6"],
  ["/stats", "学习统计", "M3 3v18h18M8 16v-4m5 4V5m5 11V9"],
  ["/bank", "我的题库", "M3 4h5v16H3z M8 4h5v16H8z M14 5l4-1 4 15-4 1z"],
  ["/import", "导入题库", "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5"],
  [
    "/settings",
    "偏好设置",
    "M3 7h4m4 0h10M3 17h10m4 0h4M7 5h4v4H7zM13 15h4v4h-4z",
  ],
];
function App() {
  const path = useLocation().pathname,
    navigate = useNavigate();
  const [data, setData] = useState<{
      today: Today;
      config: Settings;
      cards: Card[];
    }>(),
    [message, notify] = useState(""),
    [session, setSession] = useState<Session>(),
    [help, toggle] = useState(false);
  const shortcuts = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (help && shortcuts.current) {
      return onDismiss(shortcuts.current, () => toggle(false));
    }
  }, [help]);
  async function reload() {
    try {
      const [today, config, cards] = await Promise.all([
        api<Today>("today"),
        api<Settings>("settings"),
        api<Card[]>("questions"),
      ]);
      setData({ today, config, cards });
    } catch (e) {
      notify((e as Error).message);
    }
  }
  useEffect(() => {
    reload();
    const onFocus = () => {
      if (!location.hash.startsWith("#/session/")) reload();
    };
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, []);
  useEffect(() => {
    window.scrollTo(0, 0);
    notify("");
    if (path.startsWith("/session/")) {
      setSession(undefined);
      loadSession(path.split("/")[2]);
    }
  }, [path]);
  async function loadSession(id: string) {
    try {
      setSession(await api<Session>("sessions/" + id + "/next"));
      window.scrollTo(0, 0);
    } catch (e) {
      navigate("/");
      setTimeout(() => notify((e as Error).message), 50);
    }
  }
  async function begin(kind: string, ids: number[] = []) {
    try {
      const s = await api<Session>("sessions", { kind, ids });
      navigate("/session/" + s.sid);
      reload();
    } catch (e) {
      notify((e as Error).message);
    }
  }
  const props = data && { ...data, notify, reload };
  return (
    <>
      <nav>
        <div className="logo">
          <svg width="34" height="34" viewBox="0 0 36 36" fill="none">
            <circle cx="18" cy="18" r="11" fill="currentColor" />
            <ellipse
              cx="18"
              cy="18"
              rx="18"
              ry="6"
              stroke="currentColor"
              strokeWidth="2"
              transform="rotate(-38 18 18)"
            />
            <path d="M12 18q6-1 6-7 1 6 6 7-5 1-6 7-1-6-6-7" fill="white" />
          </svg>
          Halley
        </div>
        {nav.map(([url, title, d]) => (
          <NavLink end={url !== "/mock"} key={url} to={url}>
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              stroke="currentColor"
              strokeWidth="1.75"
              fill="none"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d={d} />
            </svg>
            {title}
          </NavLink>
        ))}
        <footer>
          <i /> 本机存储 <small>Halley · v0.1</small>
        </footer>
      </nav>
      <main>
        <header className="between">
          <h1>
            {nav.find(
              (n) => n[0] === (path.startsWith("/mock/") ? "/mock" : path),
            )?.[1] || "卡片练习"}
          </h1>
          {data && (
            <span>
              {new Date(data.today.day + "T12:00:00").toLocaleDateString(
                "zh-CN",
                { month: "long", day: "numeric", weekday: "long" },
              )}
            </span>
          )}
        </header>
        {message && (
          <button role="status" className="notice" onClick={() => notify("")}>
            {message}　×
          </button>
        )}
        {!props ? (
          <p>正在连接本地题库…</p>
        ) : path === "/" ? (
          <Home {...props} begin={begin} />
        ) : path === "/mock" || path.startsWith("/mock/") ? (
          <Mock {...props} id={path.split("/")[2]} />
        ) : path === "/stats" ? (
          <Stats cards={props.cards} start={(ids) => begin("drill", ids)} />
        ) : path === "/settings" ? (
          <Preferences {...props} />
        ) : path === "/import" ? (
          <>
            <ImportPage {...props} />
            <Packs {...props} />
          </>
        ) : path.startsWith("/session/") ? (
          session && (
            <Exercise
              key={session.sid + "-" + session.turn}
              session={session}
              next={() => loadSession(String(session.sid))}
              reload={reload}
            />
          )
        ) : (
          <Bank
            key={path}
            cards={props.cards}
            drill={path === "/practice"}
            start={(ids) => begin("drill", ids)}
          />
        )}
      </main>
      <div ref={shortcuts}>
        <button
          aria-expanded={help}
          className="help ghost"
          aria-label="快捷键"
          onClick={() => toggle(!help)}
        >
          ?
        </button>
        {help && (
          <section className="hotkeys">
            <h3>练习快捷键</h3>
            <p>T 自己回答　P 显示要点</p>
            <p>S 自评　M 离线选择题</p>
            <p>数字键勾选　Enter 提交多选</p>
            <p>⌘ + Enter 提交回答</p>
            <p>空格 翻面　→ 下一题</p>
          </section>
        )}
      </div>
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  <HashRouter>
    <App />
  </HashRouter>,
);
