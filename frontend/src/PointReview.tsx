export type PointSet = { quiz: boolean; options: string[] };
export function PointReview({
  review,
  selected,
  correct,
  disabled,
  toggle,
  submit,
}: {
  review: PointSet;
  selected: number[];
  correct?: number[];
  disabled: boolean;
  toggle: (i: number) => void;
  submit: () => void;
}) {
  return (
    <div className="checklist">
      <div className="between">
        <h3>
          {review.quiz
            ? "选出这道题的全部正确要点"
            : "自查 · 勾选刚才想到的要点"}
        </h3>
        <small>
          已选 {selected.length} / {review.options.length}
        </small>
      </div>
      <p>
        {review.quiz
          ? "包含干扰项，全选对才通过。"
          : "本题没有干扰项。请按实际回忆勾选，未选的要点会标为遗漏。"}
      </p>
      {review.options.map((text, i) => {
        const checked = selected.includes(i);
        const missed = correct?.includes(i) && !checked;
        const wrong = correct && !correct.includes(i) && checked;
        return (
          <label
            key={i}
            className={
              "checkitem " +
              (wrong || missed ? "miss" : checked ? "picked" : "")
            }
          >
            <input
              type="checkbox"
              checked={checked}
              disabled={disabled || !!correct}
              onChange={() => toggle(i)}
            />
            <span>{text}</span>
            <small>
              {wrong
                ? "误选"
                : missed
                  ? "遗漏"
                  : correct
                    ? checked
                      ? "已覆盖"
                      : "干扰项"
                    : i < 9
                      ? i + 1
                      : ""}
            </small>
          </label>
        );
      })}
      {!correct && (
        <button onClick={submit} disabled={disabled}>
          {selected.length ? "核对要点　↵" : "一个都没想到"}
        </button>
      )}
    </div>
  );
}
