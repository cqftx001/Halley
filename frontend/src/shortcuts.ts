export function onDismiss(panel: HTMLElement, close: () => void) {
  const doc = panel.ownerDocument;
  function outside(e: MouseEvent) {
    if (!e.composedPath().includes(panel)) close();
  }
  function escape(e: KeyboardEvent) {
    if (e.key === "Escape") close();
  }
  doc.addEventListener("click", outside, { capture: true });
  doc.addEventListener("keydown", escape);
  return () => {
    doc.removeEventListener("click", outside, { capture: true });
    doc.removeEventListener("keydown", escape);
  };
}
