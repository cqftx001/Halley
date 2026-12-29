import re
from collections import Counter, defaultdict


def parse_sources(detail, patterns, warnings=None):
    refs = {}
    anchors = defaultdict(set)
    metadata = {}
    warned = set()

    def remember(item, meta=None):
        key = item["id"]
        if key not in refs:
            refs[key] = item
            metadata[key] = meta
            return
        conflict = refs[key] != item or (meta is not None and metadata[key] != meta)
        if conflict and warnings is not None and key not in warned:
            warned.add(key)
            warnings.append(f"{key} 来源冲突，已保留第一条记录")

    anchor = None
    for line in detail.splitlines():
        if m := re.match(r'<a id="([^"]+)"', line):
            anchor = m[1]
        m = re.match(r"\s*- `([A-Z0-9-]+)`（(.*?)）(.*)", line)
        if not m:
            continue
        key, meta, text = m.groups()
        company = next(
            (
                v
                for k, v in [("-BYTE-", "字节"), ("-TX-", "腾讯"), ("-BD-", "百度")]
                if k in key
            ),
            meta.split("·")[0].split("，")[0] or "未注明",
        )
        n = re.search(r"(\d+)\s*篇", meta)
        month = re.search(r"\d{4}-\d\d", meta)
        item = {
            "id": key,
            "company": company,
            "count": int(n[1]) if n else 1,
            "text": text,
            "month": month[0] if month else "",
        }
        remember(item, meta)
        if anchor:
            anchors[key].add(anchor)
    for k, n, t in re.findall(
        r"^\| `(P\d\d)`[^|]*\|\s*(\d+)\s*\|([^|]+)",
        patterns.split("\n## 二")[0],
        re.MULTILINE,
    ):
        key = "ML-BYTE-" + k
        remember({"id": key, "company": "字节", "count": int(n), "text": t.strip()})
    return refs, anchors


def ids(line, project):
    if project:
        return list(
            dict.fromkeys("ML-BYTE-" + i for i in re.findall(r"\b(P\d{2})\b", line))
        )

    def expand(m):
        first, last = int(m[2]), int(m[3])
        if last < first or last - first > 200:
            raise ValueError("来源范围异常")
        return " ".join(f"`{m[1]}{i:02}`" for i in range(first, last + 1))

    line = re.sub(r"`(EXP-\d+-Q)(\d+)`[～~]`Q(\d+)`", expand, line)
    return list(dict.fromkeys(re.findall(r"`([A-Z0-9-]+)`", line)))


def enrich(cards, files, warnings):
    refs, anchors = parse_sources(
        files.get("topics-detail.md", ""),
        files.get("project-questions.md", ""),
        warnings,
    )
    table = (
        files.get("topics.md", "")
        .split("## 按分类的完整清单")[-1]
        .split("## 按公司看")[0]
    )
    totals = dict(re.findall(r"\]\(topics-detail.md#([^)]+)\) \| (\d+) \|", table))
    votes = defaultdict(Counter)
    for card in cards:
        companies = Counter()
        counted = set()
        for key in ids(card.source, card.project):
            if key not in refs:
                warnings.append(f"{card.id} 来源缺失 {key}")
                continue
            ref = refs[key]
            card.refs.append(ref)
            if not card.project:
                votes[card.id.split(".")[0]].update(anchors[key])
            unit = (
                re.sub(r"-Q\d+$", "", key) if key.startswith(("EXP-", "WEB-")) else key
            )
            if unit not in counted:
                companies[ref["company"]] += ref["count"]
                counted.add(unit)
        card.freq = sum(companies.values())
        card.freq_by_company = dict(companies)
        card.exp_sets = sum(k.startswith("EXP-") for k in counted)
    for group, c in votes.items():
        matches = c.most_common(2)
        if (
            not matches
            or matches[0][0] not in totals
            or len(matches) > 1
            and matches[0][1] == matches[1][1]
        ):
            warnings.append(f"{group} 索引匹配不明确，使用速记合计")
            continue
        for card in cards:
            if card.id.split(".")[0] == group:
                card.topic_total = int(totals[matches[0][0]])
