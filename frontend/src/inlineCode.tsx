// 只处理成对的单反引号，题干中的 HTML 仍由 React 当作文本转义。
export function inlineCode(text: string) {
  return text
    .split(/(?<!`)`([^`\n]+)`(?!`)/u)
    .map((part, i) => (i % 2 ? <code key={i}>{part}</code> : part));
}
