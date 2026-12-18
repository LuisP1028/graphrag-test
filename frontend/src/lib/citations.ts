export type AnswerSegment =
  | { kind: "text"; text: string }
  | { kind: "cite"; citeId: string }
  | { kind: "ungrounded"; text: string };

const CITE_RE = /\[((?:T|A|E|R|M):[A-Za-z0-9_>:-]+)\]/g;

const SCALE_MAP: Record<string, string> = {
  trillion: "T",
  t: "T",
  billion: "B",
  b: "B",
  million: "M",
  m: "M",
  thousand: "K",
  k: "K",
};

const NUM_TOKEN_RE =
  /(?:(?:[-−–]\s*)?\$\s*\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:trillion|billion|million|thousand|[TBMK]))?(?![A-Za-z])|(?:[-−–]\s*)?\d+(?:\.\d+)?\s*%)/gi;

function normalizeNumericToken(raw: string): string {
  const cleaned = raw.replace("−", "-").replace("–", "-").trim();
  if (cleaned.endsWith("%")) {
    const m = /^(-?)\s*(\d+(?:\.\d+)?)\s*%$/.exec(cleaned);
    if (!m) return cleaned;
    const val = parseFloat(m[2]);
    const sign = m[1] && Math.abs(val) > 1e-12 ? "-" : "+";
    return `PCT:${sign}${val.toFixed(2)}%`;
  }
  const m = /^(-?)\s*\$\s*(\d+(?:,\d{3})*(?:\.\d+)?)\s*(trillion|billion|million|thousand|[TBMK])?$/i.exec(
    cleaned
  );
  if (!m) return cleaned;
  const val = parseFloat(m[2].replace(/,/g, ""));
  const sign = m[1] && Math.abs(val) > 1e-12 ? "-" : "+";
  const unit = m[3] ? SCALE_MAP[m[3].toLowerCase()] ?? "" : "";
  if (unit) return `USD:${sign}${val.toFixed(2)}${unit}`;
  if (Math.abs(val - Math.round(val)) < 1e-9) return `USD:${sign}${val.toFixed(0)}`;
  return `USD:${sign}${val.toFixed(2)}`;
}

function splitUngroundedText(text: string, ungroundedSet: Set<string>): AnswerSegment[] {
  if (ungroundedSet.size === 0 || !text) {
    return text ? [{ kind: "text", text }] : [];
  }
  const out: AnswerSegment[] = [];
  let last = 0;
  NUM_TOKEN_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = NUM_TOKEN_RE.exec(text)) !== null) {
    const key = normalizeNumericToken(m[0]);
    if (ungroundedSet.has(key)) {
      if (m.index > last) {
        out.push({ kind: "text", text: text.slice(last, m.index) });
      }
      out.push({ kind: "ungrounded", text: m[0] });
      last = m.index + m[0].length;
    }
  }
  if (last < text.length) {
    out.push({ kind: "text", text: text.slice(last) });
  }
  return out;
}

export function parseAnswerSegments(
  answer: string,
  ungroundedNumbers: string[] = []
): AnswerSegment[] {
  const ungroundedSet = new Set(ungroundedNumbers);
  const segments: AnswerSegment[] = [];
  let lastIndex = 0;
  CITE_RE.lastIndex = 0;

  let match: RegExpExecArray | null;
  while ((match = CITE_RE.exec(answer)) !== null) {
    if (match.index > lastIndex) {
      segments.push(...splitUngroundedText(answer.slice(lastIndex, match.index), ungroundedSet));
    }
    segments.push({ kind: "cite", citeId: match[1] });
    lastIndex = match.index + match[0].length;
  }

  if (lastIndex < answer.length) {
    segments.push(...splitUngroundedText(answer.slice(lastIndex), ungroundedSet));
  }

  return segments;
}
