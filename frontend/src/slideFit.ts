/**
 * The TypeScript side of `backend/app/services/text_fit.py` — the same
 * wrap-and-shrink arithmetic the .pptx builder runs, so the slide editor
 * can show the font size a slide will actually be set at instead of
 * guessing.
 *
 * Deliberately *not* a reimplementation with its own constants: every
 * number comes from the `layout.metrics` object the backend ships with a
 * generated presentation (`text_fit.manifest()`). Only the algorithm lives
 * here, and it is short enough to keep in step by eye. If the two ever do
 * drift, the symptom is a preview that disagrees with the saved file by a
 * point or two — not a broken deck.
 */

/** `text_fit.manifest()` — the measurement constants, server-supplied. */
export interface FitMetrics {
  char_widths: Record<string, number>;
  default_char_width: number;
  family_scale: Record<string, number>;
  default_family_scale: number;
  bold_scale: number;
  safety: number;
  heading_safety: number;
  line_height: number;
  inset_x: number;
  inset_y: number;
  bullet_indent: number;
  space_before_ratio: number;
}

/** What one content slide's text has to be set at to fit its box. */
export interface SlideFit {
  heading_pt: number;
  body_pt: number;
  space_after_pt: number;
  overflows: boolean;
  box: { x: number; y: number; w: number; h: number };
}

const BOLD_RE = /\*\*(.+?)\*\*|\*(.+?)\*|_(.+?)_/g;

/** One run of a bullet's inline markdown, mirroring
 * `markdown_outline.parse_inline` — used both for measuring (markers are
 * not drawn, so they must not be counted) and for rendering the preview
 * with real bold/italic instead of visible asterisks. */
export interface InlineRun {
  text: string;
  bold: boolean;
  italic: boolean;
}

export function parseInline(text: string): InlineRun[] {
  const runs: InlineRun[] = [];
  let pos = 0;
  BOLD_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = BOLD_RE.exec(text)) !== null) {
    if (m.index > pos) runs.push({ text: text.slice(pos, m.index), bold: false, italic: false });
    if (m[1] !== undefined) runs.push({ text: m[1], bold: true, italic: false });
    else runs.push({ text: m[2] ?? m[3] ?? "", bold: false, italic: true });
    pos = m.index + m[0].length;
  }
  if (pos < text.length) runs.push({ text: text.slice(pos), bold: false, italic: false });
  return runs.length > 0 ? runs : [{ text, bold: false, italic: false }];
}

export function plainText(text: string): string {
  return parseInline(text)
    .map((r) => r.text)
    .join("");
}

function charWidth(ch: string, m: FitMetrics): number {
  const direct = m.char_widths[ch];
  if (direct !== undefined) return direct;
  // Mirrors Python's unicodedata.normalize("NFKD", ch)[0]: a composed
  // "ă"/"ș"/"ț" has the same advance as its base letter, and the table
  // only carries the bases.
  const base = ch.normalize("NFKD")[0];
  const folded = base === undefined ? undefined : m.char_widths[base];
  return folded !== undefined ? folded : m.default_char_width;
}

export function familyScale(font: string, m: FitMetrics): number {
  const scale = m.family_scale[(font || "").trim().toLowerCase()];
  return scale !== undefined ? scale : m.default_family_scale;
}

export function textWidthEm(text: string, font: string, bold: boolean, m: FitMetrics): number {
  let total = 0;
  for (const ch of text) total += charWidth(ch, m);
  return total * familyScale(font, m) * (bold ? m.bold_scale : 1);
}

export function lineCount(
  text: string,
  widthIn: number,
  sizePt: number,
  font: string,
  bold: boolean,
  m: FitMetrics,
  safety: number = m.safety
): number {
  if (!text.trim()) return 1;
  const columnEm = (widthIn * 72) / Math.max(sizePt, 1) / safety;
  if (columnEm <= 0) return 1;

  let lines = 1;
  let current = 0;
  const space = charWidth(" ", m) * familyScale(font, m);
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const wordEm = textWidthEm(word, font, bold, m);
    const advance = current === 0 ? wordEm : space + wordEm;
    if (current + advance <= columnEm || current === 0) {
      current += advance;
    } else {
      lines += 1;
      current = wordEm;
    }
  }
  return lines;
}

export function blockHeightIn(
  paragraphs: string[],
  widthIn: number,
  sizePt: number,
  font: string,
  spaceAfterPt: number,
  m: FitMetrics
): number {
  if (paragraphs.length === 0) return 0;
  let totalPt = 0;
  paragraphs.forEach((text, i) => {
    totalPt += lineCount(text, widthIn, sizePt, font, false, m) * sizePt * m.line_height;
    if (i > 0) totalPt += sizePt * m.space_before_ratio;
    if (i < paragraphs.length - 1) totalPt += spaceAfterPt;
  });
  return totalPt / 72;
}

/** `text_fit.fit_body_size`. `bullets` may still carry their markdown
 * markers — they are stripped here, exactly as the Python side does. */
export function fitBodySize(
  bullets: string[],
  boxWIn: number,
  boxHIn: number,
  basePt: number,
  font: string,
  spaceAfterPt: number,
  minPt: number,
  m: FitMetrics
): { bodyPt: number; spaceAfterPt: number; overflows: boolean } {
  const paragraphs = bullets.map(plainText);
  const textW = Math.max(boxWIn - 2 * m.inset_x - m.bullet_indent, 0.5);
  const textH = Math.max(boxHIn - 2 * m.inset_y, 0.5);

  for (let size = Math.floor(basePt); size >= minPt; size--) {
    const gap = (spaceAfterPt * size) / basePt;
    if (blockHeightIn(paragraphs, textW, size, font, gap, m) <= textH) {
      return { bodyPt: size, spaceAfterPt: Math.round(gap * 10) / 10, overflows: false };
    }
  }
  return {
    bodyPt: minPt,
    spaceAfterPt: Math.round(((spaceAfterPt * minPt) / basePt) * 10) / 10,
    overflows: true,
  };
}

/** `text_fit.fit_heading_size`. */
export function fitHeadingSize(
  text: string,
  boxWIn: number,
  boxHIn: number,
  basePt: number,
  font: string,
  minPt: number,
  m: FitMetrics,
  insetX: number = m.inset_x
): number {
  const plain = plainText(text);
  const textW = Math.max(boxWIn - 2 * insetX, 0.5);
  const textH = Math.max(boxHIn - 2 * m.inset_y, 0.3);
  for (let size = Math.floor(basePt); size >= minPt; size--) {
    const lines = lineCount(plain, textW, size, font, true, m, m.heading_safety);
    if ((lines * size * m.line_height) / 72 <= textH) return size;
  }
  return minPt;
}
