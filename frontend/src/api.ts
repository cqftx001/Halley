export const labels = { core: "核心", common: "常考", extended: "扩展" };
export type Tier = keyof typeof labels;
export const tiers = Object.keys(labels) as Tier[];
export type Settings = {
  interview: string;
  mynotes: string;
  interview_url: string;
  interview_branch: string;
  mynotes_url: string;
  mynotes_branch: string;
  goal: number;
  new_limit: number;
  tiers: Tier[];
  projects: boolean;
  core: number;
  common: number;
  main: number;
  intervals: number[];
  asr_mode: "auto" | "cpu";
  model: string;
  timeout: number;
  decision_timeout: number | null;
  threshold: number;
};
export type Card = {
  uid: number;
  id: string;
  title: string;
  topic: string;
  answer_short: string;
  answer_detail: string;
  points: string[];
  project: boolean;
  paused: boolean;
  reference?: boolean;
  warning: string;
  planned: boolean;
  tier: Tier;
  freq: number;
  freq_by_company: Record<string, number>;
  stage: number;
  level: number;
  reps: number;
  lapses: number;
  last_pass: number | null;
  due: string | null;
  mcqs: number;
  refs: {
    id: string;
    text: string;
    count: number;
    company: string;
    month?: string;
  }[];
  follow_ups: { q: string; a: string }[];
};
export type Props = {
  notify: (msg: string) => void;
  reload: () => void;
  config: Settings;
  cards: Card[];
};
export async function api<T>(
  name: string,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
): Promise<T> {
  const r = await fetch("/api/" + name, {
    method,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await r.json();
  if (!r.ok)
    throw Error(
      Array.isArray(data.detail)
        ? data.detail
            .map(
              (d: { loc: string[]; msg: string }) =>
                d.loc.slice(1).join(".") + " " + d.msg,
            )
            .slice(0, 3)
            .join(" / ")
        : data.detail || "请求失败",
    );
  return data;
}
export function download(data: unknown, name: string) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
