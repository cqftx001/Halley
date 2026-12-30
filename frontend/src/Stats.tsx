import { inlineCode } from "./inlineCode";
import { useState, useEffect } from "react";
import { api, labels, tiers, type Tier, type Card } from "./api";
import { rate, type WeakTopic } from "./study";
import { topicLabel } from "./topic";

type Drill = { start: (ids: number[]) => void };
type Report = {
  levels: Record<Tier, number[]>;
  categories: Record<string, { total: number; mastered: number }>;
  days: { day: string; total: number; passed: number }[];
  mistakes: number[];
  weak: WeakTopic[];
};

export function WeakTopics({
  groups,
  start,
  home = false,
}: Drill & { groups: WeakTopic[]; home?: boolean }) {
  return (
    <section>
      <div className="between">
        <h2>薄弱知识点</h2>
        {home && <a href="#/stats">学习统计 →</a>}
      </div>
      <small>
        近 30 天作答至少 3 次，按通过率从低到高显示前 5 个。补练不重复计入。
      </small>
      {groups.length === 0 && (
        <p className="row">还没有达到统计门槛的知识点。</p>
      )}
      {groups.map((g) => (
        <div className="between stat-line" key={g.key}>
          <div>
            <b>{topicLabel(g.topic)}</b>
            <small>
              {g.key} · 通过 {g.passed}/{g.total} · 累计失误 {g.lapses} 天
            </small>
          </div>
          <strong>{rate(g.passed, g.total)}</strong>
          <button className="ghost" onClick={() => start(g.ids)}>
            练这个
          </button>
        </div>
      ))}
    </section>
  );
}

function Activity({ days }: { days: Report["days"] }) {
  const [selected, select] = useState(29);
  const max = Math.max(1, ...days.map((d) => d.total));
  const detail = (d: Report["days"][number]) =>
    d.day.slice(5).replace("-", "/") +
    "　" +
    d.total +
    " 次 · 通过率 " +
    rate(d.passed, d.total);
  return (
    <section>
      <div className="between">
        <h2>近 30 天作答</h2>
        <span aria-live="polite">{detail(days[selected])}</span>
      </div>
      <small>
        柱高表示作答数，绿色为通过，橙色为未通过。选择日期查看详情。
      </small>
      <div className="activity">
        {days.map((d, i) => (
          <button
            key={d.day}
            aria-label={detail(d)}
            aria-pressed={selected === i}
            title={detail(d)}
            onMouseEnter={() => select(i)}
            onFocus={() => select(i)}
            onClick={() => select(i)}
          >
            <span
              className={d.total ? "" : "idle"}
              style={{
                height: d.total ? Math.max(2, (d.total / max) * 100) + "%" : 0,
              }}
            >
              <i style={{ height: rate(d.passed, d.total || 1) }} />
            </span>
          </button>
        ))}
      </div>
      <div className="between">
        <small>{days[0].day}</small>
        <small>今天</small>
      </div>
    </section>
  );
}

export function Stats({ cards, start }: { cards: Card[] } & Drill) {
  const [data, set] = useState<Report>(),
    [error, fail] = useState("");
  useEffect(() => {
    let alive = true;
    api<Report>("stats")
      .then((d) => {
        if (alive) {
          set(d);
          fail("");
        }
      })
      .catch((e) => {
        if (alive) fail(e.message);
      });
    return () => {
      alive = false;
    };
  }, [cards]);
  if (error) return <p role="alert">{error}</p>;
  if (!data) return <p>正在汇总练习记录…</p>;
  const lookup = new Map(cards.map((q) => [q.uid, q]));
  return (
    <>
      <Activity days={data.days} />
      <WeakTopics groups={data.weak} start={start} />
      <section>
        <h2>层级覆盖</h2>
        <small>
          只统计当前启用的题目。L0 未通过 · L1 能识别 · L2 能独立回答 · L3
          能应对追问
        </small>
        {tiers.map((t) => {
          const counts = data.levels[t],
            total = counts.reduce((a, b) => a + b, 0);
          return (
            <div className="stat-line" key={t}>
              <div className="between">
                <b>
                  {labels[t]} · {total} 题
                </b>
                <div className="keys">
                  {counts.map((n, i) => (
                    <span key={i}>
                      <i className={"lv" + i} />L{i}　{n}
                    </span>
                  ))}
                </div>
              </div>
              <div className="stack">
                {counts.map((n, i) => (
                  <i key={i} className={"lv" + i} style={{ flexGrow: n }} />
                ))}
              </div>
            </div>
          );
        })}
      </section>
      <section>
        <h2>分类掌握度</h2>
        <small>曾达到 L2 或 L3 的题目占比</small>
        {!Object.keys(data.categories).length && (
          <p className="row">导入题库后可查看分类。</p>
        )}
        {Object.entries(data.categories).map(([name, c]) => (
          <div key={name} className="stat-line">
            <div className="between">
              <b>{name}</b>
              <span>
                {c.mastered}/{c.total}　{rate(c.mastered, c.total)}
              </span>
            </div>
            <div className="stack">
              <i className="lv3" style={{ width: rate(c.mastered, c.total) }} />
            </div>
          </div>
        ))}
      </section>
      <section>
        <div className="between">
          <h2>错题榜</h2>
          {!!data.mistakes.length && (
            <button onClick={() => start(data.mistakes)}>
              练习这 {data.mistakes.length} 题
            </button>
          )}
        </div>
        <small>按累计失误天数排序，最多 20 题。同题同一天只计一次。</small>
        {!data.mistakes.length && <p className="row">还没有错题记录。</p>}
        {data.mistakes.map((id) => {
          const q = lookup.get(id);
          return (
            q && (
              <div className="between stat-line" key={id}>
                <div>
                  <b>{inlineCode(q.title)}</b>
                  <small>
                    {q.id} · L{q.level} · 最近排期作答
                    {q.last_pass ? "通过" : "未通过"}
                  </small>
                </div>
                <strong>{q.lapses} 天</strong>
                <button className="ghost" onClick={() => start([id])}>
                  再练
                </button>
              </div>
            )
          );
        })}
      </section>
    </>
  );
}
