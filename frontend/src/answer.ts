export function appendTranscript(draft: string, text: string) {
  const part = text.trim();
  if (!part) return draft;
  return draft + (draft && !draft.endsWith("\n") ? "\n" : "") + part;
}
export function togglePoint(current: number[], i: number) {
  return current.includes(i) ? current.filter((x) => x !== i) : [...current, i];
}
export function initialMode(
  sweep: boolean,
  stage: number,
  canGrade: boolean,
  mcq: boolean,
  revealed: boolean,
) {
  if (sweep) return mcq ? "mcq" : "points";
  if (revealed) return "points";
  if (stage >= 3 && canGrade) return "text";
  if (mcq) return "mcq";
  return canGrade ? "points" : "self";
}
