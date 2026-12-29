"""Expand source notations without carrying a shorthand prefix into the next citation."""

import re

# Keep the numeric suffix as text until expansion so Q009 and P01 retain their width.
FULL = re.compile(r"([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-)([A-Z]*)([0-9]{1,12})")
SHORT = re.compile(r"([A-Z]*)([0-9]{1,12})")
PROJECT = re.compile(
    r"(?<![A-Za-z0-9_-])((?:(?:ML-BYTE|TX|BD)-)?P[0-9]{2,})(?![A-Za-z0-9_-])"
)


def ids(line, project, warnings=None, card_id=""):
    found = {}

    def warn(fragment):
        if warnings is not None:
            warnings.append(f"{card_id} 无法解析来源 ID：{fragment}".strip())

    def resolve(value, previous):
        if match := FULL.fullmatch(value):
            return match.groups()
        if match := SHORT.fullmatch(value):
            if previous and previous[1] == match[1]:
                return previous[0], match[1], match[2]
            if project and re.fullmatch(r"P[0-9]{2,}", value):
                return "ML-BYTE-", "P", match[2]
        return None

    # A separator can occur inside one code span or between two adjacent spans.
    parts = line.split("`")
    for i in range(2, len(parts) - 2, 2):
        if parts[i].strip() in ("/", "～", "~"):
            parts[i + 1] = parts[i - 1] + parts[i] + parts[i + 1]
            parts[i - 1] = None
    for i, span in enumerate(parts):
        if span is None:
            continue
        if i % 2 == 0:
            if project:
                for short in PROJECT.findall(span):
                    found["ML-BYTE-" + short if short.startswith("P") else short] = None
            continue
        if i == len(parts) - 1:
            warn("`" + span)
            continue
        previous = None
        separator = None
        tokens = re.split(r"([/～~])", span)
        if not any(resolve(token.strip(), None) for token in tokens[::2]):
            # A note link can accompany the IDs in a source line.
            if re.fullmatch(r"[^\n`]+?\.md(?:#[^\s]+)?", span.strip(), re.IGNORECASE):
                continue
            warn(span or "``")
            continue
        for token in tokens:
            if token in ("/", "～", "~"):
                separator = token
                continue
            current = resolve(token.strip(), previous)
            if not current:
                warn(token.strip() or "`" + span + "`")
                previous = None
                continue
            if separator in ("～", "~"):
                if not previous or previous[:2] != current[:2]:
                    warn(span)
                    previous = None
                    continue
                first, last = int(previous[2]), int(current[2])
                if not 0 <= last - first <= 200:
                    warn(span)
                    previous = None
                    continue
                prefix = previous[0] + previous[1]
                for number in range(first + 1, last + 1):
                    found[prefix + str(number).zfill(len(previous[2]))] = None
            else:
                found["".join(current)] = None
            previous = current
    return list(found)
