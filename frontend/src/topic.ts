export function topicLabel(topic: string) {
  return topic.replace(/\s*（\s*合计\s*\d+\s*）\s*$/u, "") || topic;
}
