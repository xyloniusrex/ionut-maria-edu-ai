import { useMemo, useRef, useState } from "react";

import {
  Outline,
  OutlineBoxes,
  PresentationLayout,
  PresentationTheme,
  RefineContext,
  Slide,
  SlideBox,
  SlideBoxes,
  SlideFit,
  saveEdit,
} from "../../api";
import {
  DragHandle,
  HANDLE_CURSORS,
  RESIZE_HANDLES,
  SlideLimits,
  applyDrag,
  formatBox,
  nudgeBox,
  resolveBox,
} from "../../slideArrange";
import {
  fitBodySize,
  fitHeadingSize,
  lineCount,
  parseInline,
  plainText,
  textWidthEm,
} from "../../slideFit";
import ArtifactSource from "../ArtifactSource";
import ExportActions from "../ExportActions";
import FollowUpPanel from "../FollowUpPanel";

interface Props {
  outline: Outline;
  diagrams?: (string | null)[];
  theme?: PresentationTheme;
  layout?: PresentationLayout;
  fit?: SlideFit[];
  refineContext: RefineContext | null;
  savedPath: string | null;
  displayPath: string | null;
}

/** The elements a teacher can move and resize on the canvas.
 *
 * Deliberately four, not everything on the slide. The header band, the
 * accent strip, the rail, the corner blob and the page number are the
 * house style — they are the same on every slide of every deck, which is
 * what makes a deck look like one deck. What varies per slide is where
 * the words and the picture sit, and that is what this moves. The closing
 * slide has nothing in this list for the same reason: every word on it is
 * written by the harness, not by the teacher.
 */
type SlideElement = "title" | "subtitle" | "body" | "diagram";

const ELEMENT_LABELS: Record<SlideElement, string> = {
  title: "Titlu",
  subtitle: "Subtitlu",
  body: "Text",
  diagram: "Diagramă",
};

// Matches services/pptx_theme.py's "general" fallback — used only when a
// result predates this field or the theme pick failed for some reason.
const FALLBACK_THEME: PresentationTheme = {
  primary: "#3F37C9",
  accent: "#FFB800",
  dark: "#1A1A2E",
  motif: "general",
  label: "General",
};

// A result generated before the deck shipped its own layout carries none,
// so the canvas falls back to the builder's values as they stand in
// services/pptx_builder.py LAYOUT + settings_store.DECK_DEFAULTS. Only
// reached for a stale result still on screen across a backend upgrade;
// everything generated since is drawn from the server's own numbers.
const FALLBACK_LAYOUT: PresentationLayout = {
  geometry: {
    slide: { w: 13.333, h: 7.5 },
    cover: {
      hero: { w: 4.6 },
      seam: { w_pt: 4 },
      chip: { x: 0.9, y: 0.9, h: 0.55, pad: 0.42, size_pt: 13 },
      title: { x: 0.9, y: 1.6, w: 7.6, h: 2.55, size_pt: 44 },
      rule: { x: 0.95, y: 4.35, w: 1.6, h_pt: 5 },
      subtitle: { x: 0.9, y: 4.6, w: 7.6, h: 1.6, size_pt: 22 },
      signature: { x: 0.9, y: 6.35, w: 7.6, h: 0.75, size_pt: 13 },
    },
    content: {
      header: { h: 1.35, size_pt: 28, pad_x: 0.6, pad_right: 1.2 },
      strip: { h_pt: 5 },
      badge: { size: 1, y: 0.18, right_gap: 0.1 },
      rail: { x: 0.6, y: 1.75, w_pt: 5, h: 5 },
      body: { x: 0.95, y: 1.8, h: 5, w_full: 11.7, w_split: 5.8, space_after_pt: 14, min_size_pt: 11 },
      diagram: { x: 7.05, y: 2.55, w: 5.85, h: 3.5 },
      footer: {
        dot: { x: 0.5, y: 7.18, size: 0.12 },
        number: { x: 11.55, y: 7.02, w: 1.1, h: 0.35, size_pt: 11 },
      },
      blob: { w: 2.6, right: 2.2, bottom: 1.4 },
    },
    closing: {
      badge: { size: 2.2, y: 1.2 },
      title: { x: 1.5, y: 4, w: 10.3, h: 1.1, size_pt: 40 },
      subtitle: { x: 1.5, y: 5.1, w: 10.3, h: 0.9, size_pt: 18 },
      signature: { x: 1.5, y: 6.1, w: 10.3, h: 0.7, size_pt: 13 },
    },
  },
  metrics: {
    char_widths: {},
    default_char_width: 0.52,
    family_scale: {},
    default_family_scale: 1.1,
    bold_scale: 1.04,
    safety: 1.06,
    heading_safety: 1.18,
    line_height: 1.2,
    inset_x: 0.1,
    inset_y: 0.05,
    bullet_indent: 0.375,
    space_before_ratio: 0.2,
  },
  images: null,
  signature: [],
  min_box_in: 0.5,
  font: "Calibri",
  body_font_size: 20,
  closing_title: "Mulțumim!",
  include_closing_slide: true,
  include_notes: true,
  show_slide_numbers: true,
  bullets_min: 4,
  bullets_max: 5,
  slides_min: 5,
  slides_max: 7,
};

function emptySlide(): Slide {
  return { heading: "", bullets: [""], notes: "" };
}

/** The `boxes` map on an outline or a slide, validated.
 *
 * Only reached for an outline that came from the JSON panel or the
 * follow-up agent — a generated deck has no boxes at all. Positions are
 * left unclamped here on purpose: `resolveBox` clamps on every read, the
 * same way the builder does, so this only has to reject what isn't a
 * number. */
function asBoxes<K extends string>(value: any, keys: K[]): Record<string, SlideBox> | undefined {
  if (!value || typeof value !== "object") return undefined;
  const result: Record<string, SlideBox> = {};
  for (const key of keys) {
    const raw = value[key];
    if (!raw || typeof raw !== "object") continue;
    const parsed = (["x", "y", "w", "h"] as const).map((field) => Number(raw[field]));
    if (parsed.some((n) => !Number.isFinite(n))) {
      throw new Error(`Caseta „${key}” trebuie să aibă x, y, w și h numerice (în inch).`);
    }
    result[key] = { x: parsed[0], y: parsed[1], w: parsed[2], h: parsed[3] };
  }
  return Object.keys(result).length > 0 ? result : undefined;
}

/** Whatever came out of the JSON panel or the follow-up agent, checked
 * before it replaces editor state — so a malformed structure is a message
 * in the panel rather than a canvas that throws mid-render. */
function asOutline(value: any): Outline {
  if (!value || typeof value !== "object") throw new Error("Structura trebuie să fie un obiect.");
  const slides = Array.isArray(value.slides) ? value.slides : null;
  if (!slides || slides.length === 0) throw new Error('Lipsește lista "slides".');
  const result: Outline = {
    title: String(value.title ?? ""),
    subtitle: value.subtitle ? String(value.subtitle) : "",
    slides: slides.map((raw: any, i: number) => {
      if (!raw || typeof raw !== "object") throw new Error(`Slide-ul ${i + 1} nu este un obiect.`);
      const slide: Slide = {
        heading: String(raw.heading ?? ""),
        bullets: Array.isArray(raw.bullets) ? raw.bullets.map((b: any) => String(b)) : [],
      };
      if (raw.notes) slide.notes = String(raw.notes);
      const boxes = asBoxes(raw.boxes, ["body", "diagram"]);
      if (boxes) slide.boxes = boxes as SlideBoxes;
      return slide;
    }),
  };
  const boxes = asBoxes(value.boxes, ["title", "subtitle"]);
  if (boxes) result.boxes = boxes as OutlineBoxes;
  return result;
}

function hexToRgb(hex: string): [number, number, number] {
  const clean = hex.replace("#", "");
  return [parseInt(clean.slice(0, 2), 16), parseInt(clean.slice(2, 4), 16), parseInt(clean.slice(4, 6), 16)];
}

function mixHex(hex: string, target: [number, number, number], pct: number): string {
  const [r, g, b] = hexToRgb(hex);
  const mixed = [r, g, b].map((c, i) => Math.round(c + (target[i] - c) * pct));
  return "#" + mixed.map((c) => Math.max(0, Math.min(255, c)).toString(16).padStart(2, "0")).join("");
}

// Mirrors services/pptx_theme.py's shade()/tint() — same math, so the
// canvas preview's gradients/accents match the real .pptx output.
function shadeHex(hex: string, pct: number): string {
  return mixHex(hex, [0, 0, 0], pct);
}

function tintHex(hex: string, pct: number): string {
  return mixHex(hex, [255, 255, 255], pct);
}

/** Inline **bold** / *italic*, rendered as real formatting — the .pptx
 * does the same (pptx_builder._rich_paragraph), so showing the raw
 * asterisks on the canvas was the preview lying about the file. They are
 * still visible while a field is being edited, which is where they're
 * actually useful. */
function RichText({ text, placeholder }: { text: string; placeholder?: string }) {
  if (!text.trim() && placeholder) return <span className="slide-placeholder">{placeholder}</span>;
  return (
    <>
      {parseInline(text).map((run, i) => (
        <span key={i} style={{ fontWeight: run.bold ? 700 : undefined, fontStyle: run.italic ? "italic" : undefined }}>
          {run.text}
        </span>
      ))}
    </>
  );
}

/** One click-to-edit piece of slide text. Rendered as formatted text
 * until it's clicked, then swapped for a textarea carrying the identical
 * font metrics, so editing doesn't make the layout jump. */
function EditableText({
  value,
  onChange,
  placeholder,
  className,
  style,
  active,
  onActivate,
  onBlur,
  readOnly,
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  className?: string;
  style?: React.CSSProperties;
  active: boolean;
  onActivate: () => void;
  onBlur: () => void;
  readOnly?: boolean;
}) {
  if (readOnly) {
    return (
      <div className={className} style={style}>
        <RichText text={value} placeholder={placeholder} />
      </div>
    );
  }
  if (active) {
    return (
      <textarea
        autoFocus
        className={className}
        style={style}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        onBlur={onBlur}
      />
    );
  }
  return (
    <div className={`${className || ""} slide-editable`} style={style} onClick={onActivate} title="Click pentru a edita">
      <RichText text={value} placeholder={placeholder} />
    </div>
  );
}

/** The selection box PowerPoint draws around a shape: a dashed outline
 * you can drag from anywhere inside, plus eight corner/edge handles once
 * it is the selected one.
 *
 * Only the selected element shows handles. With eight of them on every
 * box at once the canvas becomes a field of dots, and on a 120px
 * thumbnail they would be bigger than the slide's own text. */
function ArrangeFrame({
  box,
  label,
  selected,
  inch,
  onBegin,
}: {
  box: SlideBox;
  label: string;
  selected: boolean;
  inch: (value: number) => string;
  onBegin: (event: React.PointerEvent, handle: DragHandle, box: SlideBox) => void;
}) {
  return (
    <div
      className={selected ? "arrange-frame arrange-frame-on" : "arrange-frame"}
      style={{ left: inch(box.x), top: inch(box.y), width: inch(box.w), height: inch(box.h) }}
      onPointerDown={(event) => onBegin(event, "move", box)}
      title={`${label} — trage ca să muți`}
    >
      <span className="arrange-frame-label">{label}</span>
      {selected &&
        RESIZE_HANDLES.map((handle) => (
          <span
            key={handle}
            className={`arrange-handle arrange-handle-${handle}`}
            style={{ cursor: HANDLE_CURSORS[handle] }}
            onPointerDown={(event) => {
              // Without this the frame's own move-drag starts too, and
              // the box both resizes and runs away from the pointer.
              event.stopPropagation();
              onBegin(event, handle, box);
            }}
          />
        ))}
    </div>
  );
}

type Field = { kind: "title" } | { kind: "subtitle" } | { kind: "heading" } | { kind: "bullet"; index: number };

function sameField(a: Field | null, b: Field): boolean {
  if (!a || a.kind !== b.kind) return false;
  return a.kind !== "bullet" || a.index === (b as { index: number }).index;
}

/**
 * One slide, drawn from the geometry the .pptx was actually built with.
 *
 * Every position and every font size is expressed in `cqw` — hundredths
 * of the canvas's own width — so the same component renders a correct
 * 120px thumbnail and a correct 760px editing canvas, and both stay in
 * proportion when the window is resized. The previous version mixed
 * percentages with `vw` font sizes, which tied the text size to the
 * browser window rather than to the slide: the same deck looked
 * differently proportioned at different window widths, and matched the
 * saved file at none of them.
 */
function SlideCanvas({
  kind,
  layout,
  theme,
  title,
  subtitle,
  slide,
  fit,
  diagram,
  index,
  total,
  interactive,
  editingField,
  outlineBoxes,
  limits,
  arrange,
  innerRef,
  onEdit,
  onActivate,
  onBlur,
}: {
  kind: "cover" | "content" | "closing";
  layout: PresentationLayout;
  theme: PresentationTheme;
  title: string;
  subtitle: string;
  slide?: Slide;
  fit?: SlideFit;
  diagram?: string | null;
  index?: number;
  total?: number;
  interactive: boolean;
  editingField?: Field | null;
  // The cover's own box overrides. Not on `slide` because the cover is
  // generated from the title and subtitle rather than being one of them.
  outlineBoxes?: OutlineBoxes;
  limits: SlideLimits;
  // Present only on the one canvas being arranged — the thumbnails and
  // the read-only previews pass nothing and render exactly as before.
  arrange?: {
    selected: SlideElement | null;
    onBegin: (
      event: React.PointerEvent,
      element: SlideElement,
      handle: DragHandle,
      box: SlideBox
    ) => void;
  };
  innerRef?: React.Ref<HTMLDivElement>;
  onEdit?: (field: Field, value: string) => void;
  onActivate?: (field: Field) => void;
  onBlur?: () => void;
}) {
  const g = layout.geometry;
  const slideW = g.slide.w;
  // The whole coordinate system: inches on the real slide -> hundredths
  // of the canvas width. Vertical offsets use the same unit because the
  // canvas is locked to the slide's aspect ratio.
  const inch = (v: number) => `${(v / slideW) * 100}cqw`;
  const pt = (v: number) => `${(v / 72 / slideW) * 100}cqw`;
  const fontStack = `"${layout.font}", "Carlito", "Liberation Sans", system-ui, sans-serif`;

  /** The height in inches that `text` occupies at `sizePt` in a column
   * `widthIn` wide. Every editable box is sized to exactly this, so the
   * textarea that swaps in on click occupies the same rectangle the
   * rendered text did — without it, a browser's default two-row textarea
   * makes the slide jump the moment anything is clicked. */
  const textHeight = (text: string, widthIn: number, sizePt: number, bold: boolean, safety?: number) =>
    (lineCount(plainText(text), widthIn, sizePt, layout.font, bold, layout.metrics, safety) *
      sizePt *
      layout.metrics.line_height) /
    72;

  const field = (f: Field, value: string, className: string, style: React.CSSProperties) => (
    <EditableText
      value={value}
      className={className}
      style={style}
      active={!!editingField && sameField(editingField, f)}
      // While arranging, every text box is a thing being moved rather
      // than a thing being typed into: a click has to start a drag, and
      // a pointer-drag inside a textarea selects text instead.
      readOnly={!interactive || !!arrange}
      onActivate={() => onActivate?.(f)}
      onBlur={() => onBlur?.()}
      onChange={(v) => onEdit?.(f, v)}
    />
  );

  /** The teacher's credit line, exactly as the .pptx will carry it (see
   * services/signature.py). Drawn here so the cover on screen is not
   * missing a line the file has. */
  const signature = (spec: any, align: "left" | "center") =>
    layout.signature.length > 0 && (
      <div
        className="slide-text slide-signature"
        style={{
          left: inch(spec.x),
          top: inch(spec.y),
          width: inch(spec.w),
          height: inch(spec.h),
          fontSize: pt(spec.size_pt),
          color: tintHex(theme.primary, 0.78),
          textAlign: align,
        }}
      >
        {layout.signature.map((line, i) => (
          <div key={i} style={i > 0 ? { fontSize: pt(spec.size_pt - 1) } : undefined}>
            {line}
          </div>
        ))}
      </div>
    );

  if (kind === "cover" || kind === "closing") {
    const cover = g.cover;
    const closing = g.closing;
    const isCover = kind === "cover";
    // The cover's two text boxes, wherever they have been dragged to.
    const titleBox = resolveBox(outlineBoxes?.title, cover.title, limits);
    const subtitleBox = resolveBox(outlineBoxes?.subtitle, cover.subtitle, limits);
    const background = isCover
      ? `linear-gradient(135deg, ${theme.primary}, ${shadeHex(theme.primary, 0.5)})`
      : `linear-gradient(135deg, ${shadeHex(theme.primary, 0.5)}, ${theme.primary})`;

    // pptx_builder.cover_chip_width_in, mirrored.
    const chipW = Math.max(
      1.5,
      textWidthEm(theme.label.toUpperCase(), layout.font, true, layout.metrics) * (cover.chip.size_pt / 72) +
        2 * cover.chip.pad
    );
    const titlePt = fitHeadingSize(
      title,
      titleBox.w,
      titleBox.h,
      cover.title.size_pt,
      layout.font,
      26,
      layout.metrics
    );
    const coverSubPt = fitHeadingSize(
      subtitle,
      subtitleBox.w,
      subtitleBox.h,
      cover.subtitle.size_pt,
      layout.font,
      14,
      layout.metrics
    );
    const closingSubPt = fitHeadingSize(
      subtitle,
      closing.subtitle.w,
      closing.subtitle.h,
      closing.subtitle.size_pt,
      layout.font,
      12,
      layout.metrics
    );

    return (
      <div ref={innerRef} className="slide-canvas" style={{ background, fontFamily: fontStack }}>
        {isCover ? (
          <>
            <div
              className="slide-blob"
              style={{
                left: inch(-1.4),
                top: inch(5.6),
                width: inch(3.2),
                height: inch(3.2),
                background: tintHex(theme.primary, 0.12),
              }}
            />
            <div
              className="slide-blob"
              style={{
                left: inch(1.1),
                top: inch(6.5),
                width: inch(1.1),
                height: inch(1.1),
                background: tintHex(theme.primary, 0.06),
              }}
            />
            {layout.images?.hero && (
              <img
                className="slide-hero"
                alt=""
                src={layout.images.hero}
                style={{ left: inch(slideW - cover.hero.w), top: 0, width: inch(cover.hero.w), height: inch(g.slide.h) }}
              />
            )}
            <div
              className="slide-abs"
              style={{
                left: inch(slideW - cover.hero.w),
                top: 0,
                width: pt(cover.seam.w_pt),
                height: inch(g.slide.h),
                background: theme.accent,
              }}
            />
            {theme.motif !== "general" && (
              <div
                className="slide-cover-chip"
                style={{
                  left: inch(cover.chip.x),
                  top: inch(cover.chip.y),
                  width: inch(chipW),
                  height: inch(cover.chip.h),
                  background: theme.accent,
                  color: shadeHex(theme.accent, 0.55),
                  fontSize: pt(cover.chip.size_pt),
                }}
              >
                {theme.label.toUpperCase()}
              </div>
            )}
            {/* Bottom-anchored, exactly like the placeholder in the file
                (MSO_ANCHOR.BOTTOM): the box grows upward from the accent
                rule as the title gets longer. */}
            {field({ kind: "title" }, title, "slide-text slide-cover-title", {
              left: inch(titleBox.x),
              top: inch(
                titleBox.y +
                  titleBox.h -
                  Math.min(
                    titleBox.h,
                    textHeight(title, titleBox.w, titlePt, true, layout.metrics.heading_safety)
                  )
              ),
              width: inch(titleBox.w),
              height: inch(
                Math.min(titleBox.h, textHeight(title, titleBox.w, titlePt, true, layout.metrics.heading_safety))
              ),
              fontSize: pt(titlePt),
              color: "#fff",
            })}
            <div
              className="slide-abs"
              style={{
                left: inch(cover.rule.x),
                top: inch(cover.rule.y),
                width: inch(cover.rule.w),
                height: pt(cover.rule.h_pt),
                background: theme.accent,
              }}
            />
            {field({ kind: "subtitle" }, subtitle, "slide-text slide-cover-subtitle", {
              left: inch(subtitleBox.x),
              top: inch(subtitleBox.y),
              width: inch(subtitleBox.w),
              height: inch(
                Math.min(
                  subtitleBox.h,
                  textHeight(subtitle, subtitleBox.w, coverSubPt, false, layout.metrics.heading_safety)
                )
              ),
              fontSize: pt(coverSubPt),
              color: tintHex(theme.accent, 0.3),
            })}
            {signature(cover.signature, "left")}
            {arrange && (
              <>
                <ArrangeFrame
                  box={titleBox}
                  label={ELEMENT_LABELS.title}
                  selected={arrange.selected === "title"}
                  inch={inch}
                  onBegin={(event, handle, box) => arrange.onBegin(event, "title", handle, box)}
                />
                <ArrangeFrame
                  box={subtitleBox}
                  label={ELEMENT_LABELS.subtitle}
                  selected={arrange.selected === "subtitle"}
                  inch={inch}
                  onBegin={(event, handle, box) => arrange.onBegin(event, "subtitle", handle, box)}
                />
              </>
            )}
          </>
        ) : (
          <>
            <div
              className="slide-blob"
              style={{
                left: inch(10.6),
                top: inch(-1.2),
                width: inch(3.4),
                height: inch(3.4),
                background: tintHex(theme.primary, 0.12),
              }}
            />
            {layout.images?.badge && (
              <img
                className="slide-abs"
                alt=""
                src={layout.images.badge}
                style={{
                  left: inch((slideW - closing.badge.size) / 2),
                  top: inch(closing.badge.y),
                  width: inch(closing.badge.size),
                  height: inch(closing.badge.size),
                }}
              />
            )}
            <div
              className="slide-text slide-centered"
              style={{
                left: inch(closing.title.x),
                top: inch(closing.title.y),
                width: inch(closing.title.w),
                height: inch(closing.title.h),
                fontSize: pt(closing.title.size_pt),
                fontWeight: 700,
                color: "#fff",
              }}
            >
              {layout.closing_title}
            </div>
            <div
              className="slide-text slide-centered"
              style={{
                left: inch(closing.subtitle.x),
                top: inch(closing.subtitle.y),
                width: inch(closing.subtitle.w),
                height: inch(closing.subtitle.h),
                fontSize: pt(closingSubPt),
                color: tintHex(theme.accent, 0.2),
              }}
            >
              <RichText text={subtitle} />
            </div>
            {signature(closing.signature, "center")}
          </>
        )}
      </div>
    );
  }

  const c = g.content;
  const bullets = slide?.bullets ?? [];
  // `fit.box` already carries this slide's body override (the parent's
  // `fits` resolves it), so the text and the autofit can't disagree.
  const box = fit?.box ?? { x: c.body.x, y: c.body.y, w: diagram ? c.body.w_split : c.body.w_full, h: c.body.h };
  const diagramBox = resolveBox(slide?.boxes?.diagram, c.diagram, limits);
  const bodyPt = fit?.body_pt ?? layout.body_font_size;
  const gapPt = fit?.space_after_pt ?? c.body.space_after_pt;
  const headingPt = fit?.heading_pt ?? c.header.size_pt;

  return (
    <div ref={innerRef} className="slide-canvas" style={{ background: "#fff", fontFamily: fontStack }}>
      <div
        className="slide-blob"
        style={{
          left: inch(slideW - c.blob.right),
          top: inch(g.slide.h - c.blob.bottom),
          width: inch(c.blob.w),
          height: inch(c.blob.w),
          background: tintHex(theme.primary, 0.93),
        }}
      />
      <div
        className="slide-abs slide-content-header"
        style={{
          left: 0,
          top: 0,
          width: "100cqw",
          height: inch(c.header.h),
          paddingLeft: inch(c.header.pad_x),
          paddingRight: inch(c.header.pad_right),
          background: `linear-gradient(to right, ${theme.primary}, ${shadeHex(theme.primary, 0.3)})`,
        }}
      >
        {field({ kind: "heading" }, slide?.heading ?? "", "slide-text slide-heading", {
          position: "relative",
          width: "100%",
          height: inch(
            textHeight(
              slide?.heading ?? "",
              slideW - c.header.pad_x - c.header.pad_right,
              headingPt,
              true,
              layout.metrics.heading_safety
            )
          ),
          fontSize: pt(headingPt),
          color: "#fff",
        })}
      </div>
      <div
        className="slide-abs"
        style={{ left: 0, top: inch(c.header.h), width: "100cqw", height: pt(c.strip.h_pt), background: theme.accent }}
      />
      {layout.images?.badge && (
        <img
          className="slide-abs"
          alt=""
          src={layout.images.badge}
          style={{
            left: inch(slideW - c.badge.size - c.badge.right_gap),
            top: inch(c.badge.y),
            width: inch(c.badge.size),
            height: inch(c.badge.size),
          }}
        />
      )}
      <div
        className="slide-abs"
        style={{
          left: inch(c.rail.x),
          top: inch(c.rail.y),
          width: pt(c.rail.w_pt),
          height: inch(c.rail.h),
          background: theme.accent,
        }}
      />
      <div
        className="slide-abs slide-body"
        style={{
          left: inch(box.x),
          top: inch(box.y),
          width: inch(box.w),
          height: inch(box.h),
          padding: `${inch(layout.metrics.inset_y)} ${inch(layout.metrics.inset_x)}`,
          fontSize: pt(bodyPt),
          lineHeight: layout.metrics.line_height,
          color: theme.dark,
        }}
      >
        {bullets.map((bullet, bi) => (
          <div
            className="slide-bullet"
            key={bi}
            style={{
              marginBottom: bi < bullets.length - 1 ? pt(gapPt) : 0,
              marginTop: bi > 0 ? pt(bodyPt * layout.metrics.space_before_ratio) : 0,
            }}
          >
            <span className="slide-bullet-mark" style={{ width: inch(layout.metrics.bullet_indent) }}>
              •
            </span>
            {field({ kind: "bullet", index: bi }, bullet, "slide-text slide-bullet-text", {
              position: "relative",
              height: inch(
                textHeight(bullet, box.w - 2 * layout.metrics.inset_x - layout.metrics.bullet_indent, bodyPt, false)
              ),
            })}
          </div>
        ))}
      </div>
      {diagram && (
        <div
          className="slide-abs slide-diagram"
          style={{
            left: inch(diagramBox.x),
            top: inch(diagramBox.y),
            width: inch(diagramBox.w),
            height: inch(diagramBox.h),
          }}
        >
          <img src={diagram} alt="Diagramă" />
        </div>
      )}
      <div
        className="slide-abs"
        style={{
          left: inch(c.footer.dot.x),
          top: inch(c.footer.dot.y),
          width: inch(c.footer.dot.size),
          height: inch(c.footer.dot.size),
          borderRadius: "50%",
          background: theme.accent,
        }}
      />
      {layout.show_slide_numbers && index !== undefined && (
        <div
          className="slide-text slide-page-number"
          style={{
            left: inch(c.footer.number.x),
            top: inch(c.footer.number.y),
            width: inch(c.footer.number.w),
            height: inch(c.footer.number.h),
            fontSize: pt(c.footer.number.size_pt),
            color: tintHex(theme.dark, 0.15),
          }}
        >
          {index} / {total}
        </div>
      )}
      {arrange && (
        <>
          <ArrangeFrame
            box={box}
            label={ELEMENT_LABELS.body}
            selected={arrange.selected === "body"}
            inch={inch}
            onBegin={(event, handle, dragged) => arrange.onBegin(event, "body", handle, dragged)}
          />
          {diagram && (
            <ArrangeFrame
              box={diagramBox}
              label={ELEMENT_LABELS.diagram}
              selected={arrange.selected === "diagram"}
              inch={inch}
              onBegin={(event, handle, dragged) =>
                arrange.onBegin(event, "diagram", handle, dragged)
              }
            />
          )}
        </>
      )}
    </div>
  );
}

/** One slide, with a box override removed — and with the whole `boxes`
 * key gone once it holds nothing, so a slide that has been reset back to
 * the house style is byte-identical to one that was never dragged. That
 * is what keeps the "unsaved changes" marker honest. */
function slideWithoutBox(slide: Slide, key: keyof SlideBoxes): Slide {
  if (!slide.boxes || slide.boxes[key] === undefined) return slide;
  const boxes: SlideBoxes = { ...slide.boxes };
  delete boxes[key];
  const next: Slide = { ...slide, boxes };
  if (Object.keys(boxes).length === 0) delete next.boxes;
  return next;
}

export default function PresentationEditor({
  outline,
  diagrams,
  theme,
  layout,
  fit,
  refineContext,
  savedPath,
  displayPath,
}: Props) {
  const t = theme || FALLBACK_THEME;
  const L = layout || FALLBACK_LAYOUT;
  const [title, setTitle] = useState(outline.title);
  const [subtitle, setSubtitle] = useState(outline.subtitle || "");
  const [slides, setSlides] = useState<Slide[]>(outline.slides);
  const [slideImages, setSlideImages] = useState<(string | null)[]>(
    diagrams && diagrams.length === outline.slides.length ? diagrams : outline.slides.map(() => null)
  );
  const [outlineBoxes, setOutlineBoxes] = useState<OutlineBoxes>(outline.boxes || {});
  const [selected, setSelected] = useState<number>(outline.slides.length > 0 ? 1 : 0);
  const [editing, setEditing] = useState<Field | null>(null);
  // Arrange mode: a click moves boxes instead of editing text. A mode
  // rather than PowerPoint's click-then-click-again, because the canvas's
  // text is edited in real textareas — and a pointer-drag that starts
  // inside a textarea selects characters, which is unfixable from the
  // outside. One toggle is worth more than a clever gesture that loses.
  const [arrangeMode, setArrangeMode] = useState(false);
  const [selectedElement, setSelectedElement] = useState<SlideElement | null>(null);
  const canvasRef = useRef<HTMLDivElement>(null);
  const [dragIndex, setDragIndex] = useState<number | null>(null);
  const [path, setPath] = useState(savedPath);
  const [display, setDisplay] = useState(displayPath);
  const [status, setStatus] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // -1 when the house style has no closing slide: nothing can equal it,
  // so neither the thumbnail nor the canvas ever renders.
  const closingIndex = L.include_closing_slide ? slides.length + 1 : -1;

  // The slide's own edges plus the server's minimum box size — passed to
  // every clamp so the editor can never produce a rectangle the file
  // would then be written with differently.
  const limits: SlideLimits = useMemo(
    () => ({
      slideW: L.geometry.slide.w,
      slideH: L.geometry.slide.h,
      minIn: L.min_box_in || 0.5,
    }),
    [L]
  );

  // The same shrink-to-fit the .pptx builder runs, recomputed as the
  // teacher types — so a bullet that pushes a slide past its box shows
  // the smaller type it will actually be set in, and says so, instead of
  // the editor quietly previewing a layout the file doesn't have. The
  // server's own `fit` seeds slide 1's values; after any edit this is
  // what both the canvas and the warnings read.
  const fits = useMemo<SlideFit[]>(
    () =>
      slides.map((slide, i) => {
        const hasDiagram = !!slideImages[i];
        const c = L.geometry.content;
        // The house-style rectangle, unless this slide's body box has
        // been dragged — in which case the autofit runs against where it
        // actually is, so narrowing a box immediately shows the smaller
        // type the file will be written with.
        const box = resolveBox(
          slide.boxes?.body,
          {
            x: c.body.x,
            y: c.body.y,
            w: hasDiagram ? c.body.w_split : c.body.w_full,
            h: c.body.h,
          },
          limits
        );
        const body = fitBodySize(
          slide.bullets,
          box.w,
          box.h,
          L.body_font_size,
          L.font,
          c.body.space_after_pt,
          c.body.min_size_pt,
          L.metrics
        );
        return {
          heading_pt: fitHeadingSize(
            slide.heading,
            L.geometry.slide.w - c.header.pad_x - c.header.pad_right,
            c.header.h,
            c.header.size_pt,
            L.font,
            18,
            L.metrics,
            0
          ),
          body_pt: body.bodyPt,
          space_after_pt: body.spaceAfterPt,
          overflows: body.overflows,
          box,
        };
      }),
    [slides, slideImages, L, limits]
  );

  // Whether anything has been changed since the deck was generated. Used
  // only to say "this is exactly what's in the saved file" — which is
  // true for an untouched deck and stops being true the moment anything
  // is edited, reordered or added. Compared against the original rather
  // than tracked with a flag so an edit-then-undo is honest too.
  const dirty =
    title !== outline.title ||
    subtitle !== (outline.subtitle || "") ||
    JSON.stringify(slides) !== JSON.stringify(outline.slides) ||
    JSON.stringify(outlineBoxes) !== JSON.stringify(outline.boxes || {});

  // The server's own per-slide fit, used only while nothing has changed —
  // after a reorder or an insert the indices no longer line up with it,
  // which is exactly when `dirty` is already true.
  const serverFit = dirty ? undefined : fit;

  function updateSlide(i: number, patch: Partial<Slide>) {
    setSlides((s) => s.map((slide, idx) => (idx === i ? { ...slide, ...patch } : slide)));
  }

  function updateBullet(i: number, bi: number, text: string) {
    setSlides((s) =>
      s.map((slide, idx) => (idx === i ? { ...slide, bullets: slide.bullets.map((b, j) => (j === bi ? text : b)) } : slide))
    );
  }

  function addBullet(i: number) {
    setSlides((s) => s.map((slide, idx) => (idx === i ? { ...slide, bullets: [...slide.bullets, ""] } : slide)));
  }

  function removeBullet(i: number, bi: number) {
    setSlides((s) =>
      s.map((slide, idx) => (idx === i ? { ...slide, bullets: slide.bullets.filter((_, j) => j !== bi) } : slide))
    );
  }

  function moveBullet(i: number, bi: number, to: number) {
    setSlides((s) =>
      s.map((slide, idx) => {
        if (idx !== i || to < 0 || to >= slide.bullets.length) return slide;
        const bullets = [...slide.bullets];
        const [item] = bullets.splice(bi, 1);
        bullets.splice(to, 0, item);
        return { ...slide, bullets };
      })
    );
  }

  function addSlide() {
    setSelected(slides.length + 1);
    setSlides((s) => [...s, emptySlide()]);
    setSlideImages((d) => [...d, null]);
  }

  function duplicateSlide(i: number) {
    setSlides((s) => {
      const copy = [...s];
      copy.splice(i + 1, 0, { ...s[i], bullets: [...s[i].bullets] });
      return copy;
    });
    // The copy gets no diagram: diagrams are produced per slide at
    // generation time, and the .pptx is rebuilt without them on save
    // anyway (see handleSave).
    setSlideImages((d) => {
      const copy = [...d];
      copy.splice(i + 1, 0, null);
      return copy;
    });
    setSelected(i + 2);
  }

  function removeSlide(i: number) {
    setSlides((s) => s.filter((_, idx) => idx !== i));
    setSlideImages((d) => d.filter((_, idx) => idx !== i));
    setSelected((sel) => {
      if (sel === i + 1) return Math.max(0, i);
      if (sel > i + 1) return sel - 1;
      return sel;
    });
  }

  function moveSlide(from: number, to: number) {
    if (from === to || from < 0 || to < 0 || from >= slides.length || to >= slides.length) return;
    setSlides((s) => {
      const copy = [...s];
      const [item] = copy.splice(from, 1);
      copy.splice(to, 0, item);
      return copy;
    });
    setSlideImages((d) => {
      const copy = [...d];
      const [item] = copy.splice(from, 1);
      copy.splice(to, 0, item);
      return copy;
    });
    setSelected(to + 1);
  }

  function handleDrop(targetIndex: number) {
    if (dragIndex !== null) moveSlide(dragIndex, targetIndex);
    setDragIndex(null);
  }

  // --- arranging --------------------------------------------------------

  /** Where an element currently is. Reads the same resolved boxes the
   * canvas draws, so a keyboard nudge starts from what is on screen. */
  function elementBox(element: SlideElement): SlideBox | null {
    const g = L.geometry;
    if (element === "title") return resolveBox(outlineBoxes.title, g.cover.title, limits);
    if (element === "subtitle") return resolveBox(outlineBoxes.subtitle, g.cover.subtitle, limits);
    if (!current) return null;
    if (element === "body") return currentFit ? currentFit.box : null;
    return resolveBox(current.boxes?.diagram, g.content.diagram, limits);
  }

  function setElementBox(element: SlideElement, box: SlideBox) {
    if (element === "title" || element === "subtitle") {
      setOutlineBoxes((boxes) => ({ ...boxes, [element]: box }));
      return;
    }
    setSlides((list) =>
      list.map((slide, i) =>
        i === slideIndex ? { ...slide, boxes: { ...slide.boxes, [element]: box } } : slide
      )
    );
  }

  function resetElementBox(element: SlideElement) {
    if (element === "title" || element === "subtitle") {
      setOutlineBoxes((boxes) => {
        const next = { ...boxes };
        delete next[element];
        return next;
      });
      return;
    }
    setSlides((list) => list.map((slide, i) => (i === slideIndex ? slideWithoutBox(slide, element) : slide)));
  }

  function resetSlideBoxes() {
    setOutlineBoxes({});
    setSlides((list) =>
      list.map((slide, i) =>
        i === slideIndex ? slideWithoutBox(slideWithoutBox(slide, "body"), "diagram") : slide
      )
    );
  }

  /** Starts a move or a resize. The whole drag is computed from the box
   * the pointer went down on plus the total pointer delta — never from
   * the previous frame — so overshooting the slide edge and coming back
   * returns the box exactly where it started.
   *
   * Listeners go on `window`, not on the frame: a fast drag leaves the
   * element behind within a frame or two, and a pointerup that lands
   * anywhere else would otherwise never arrive and the box would stay
   * stuck to the pointer. */
  function beginDrag(
    event: React.PointerEvent,
    element: SlideElement,
    handle: DragHandle,
    box: SlideBox
  ) {
    const canvas = canvasRef.current;
    if (!canvas) return;
    event.preventDefault();
    setSelectedElement(element);

    // Measured once per drag: the canvas cannot resize mid-drag, and
    // re-measuring every frame is what makes dragging feel like it lags.
    const perInch = canvas.getBoundingClientRect().width / limits.slideW;
    const startX = event.clientX;
    const startY = event.clientY;

    const move = (moved: PointerEvent) => {
      setElementBox(
        element,
        applyDrag(
          box,
          handle,
          (moved.clientX - startX) / perInch,
          (moved.clientY - startY) / perInch,
          limits
        )
      );
    };
    const stop = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", stop);
      window.removeEventListener("pointercancel", stop);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", stop);
    window.addEventListener("pointercancel", stop);
  }

  const NUDGES: Record<string, [number, number]> = {
    ArrowLeft: [-1, 0],
    ArrowRight: [1, 0],
    ArrowUp: [0, -1],
    ArrowDown: [0, 1],
  };

  function handleArrangeKey(event: React.KeyboardEvent) {
    if (event.key === "Escape") {
      setSelectedElement(null);
      return;
    }
    const nudge = NUDGES[event.key];
    if (!nudge || !selectedElement) return;
    const box = elementBox(selectedElement);
    if (!box) return;
    // Arrow keys would otherwise scroll the panel out from under the
    // slide being arranged.
    event.preventDefault();
    setElementBox(selectedElement, nudgeBox(box, nudge[0], nudge[1], event.shiftKey, limits));
  }

  function toggleArrange() {
    setArrangeMode((on) => !on);
    setEditing(null);
    setSelectedElement(null);
  }

  function handleEdit(field: Field, value: string) {
    if (field.kind === "title") setTitle(value);
    else if (field.kind === "subtitle") setSubtitle(value);
    else if (field.kind === "heading") updateSlide(selected - 1, { heading: value });
    else updateBullet(selected - 1, field.index, value);
  }

  /** The deck as it stands — what gets saved, what the follow-up agent
   * is shown, and what the JSON panel displays. One function for all
   * three, so none of them can drift from the file. */
  function currentOutline(): Outline {
    const edited: Outline = { title, subtitle, slides };
    if (Object.keys(outlineBoxes).length > 0) edited.boxes = outlineBoxes;
    return edited;
  }

  /** Replaces the whole deck — from the follow-up agent or the JSON
   * panel.
   *
   * `slideMap` is how a revision keeps its pictures: it says which old
   * slide each new one came from, so a deck where the agent reworded one
   * slide keeps the other six diagrams instead of losing every picture
   * on every follow-up. Without a map (a hand-edited JSON paste, where
   * nothing can be inferred) the diagrams are dropped, which is also
   * what a manual re-save does. */
  function applyOutline(next: any, slideMap?: (number | null)[]) {
    const validated = asOutline(next);
    setTitle(validated.title);
    setSubtitle(validated.subtitle || "");
    setSlides(validated.slides);
    setOutlineBoxes(validated.boxes || {});
    setSlideImages((images) =>
      slideMap && slideMap.length === validated.slides.length
        ? slideMap.map((from) => (from === null || from === undefined ? null : images[from] ?? null))
        : validated.slides.map(() => null)
    );
    // Keep the teacher where they were looking, unless the deck got
    // shorter than that.
    const last = validated.slides.length + (L.include_closing_slide ? 1 : 0);
    setSelected((current) => Math.min(current, last));
    setEditing(null);
    setSelectedElement(null);
  }

  async function handleSave() {
    if (!path) return;
    setSaving(true);
    setStatus(null);
    try {
      const cleanSlides = slides.map((s) => ({ ...s, bullets: s.bullets.filter((b) => b.trim()) }));
      const res = await saveEdit({
        path,
        content_type: "prezentare",
        outline: { ...currentOutline(), slides: cleanSlides },
      });
      setPath(res.saved_path);
      setDisplay(res.display_path);
      // apply_edit rebuilds the .pptx from the outline alone — diagrams
      // aren't regenerated on a manual save (see skills/prezentare.py), so
      // the preview must stop showing them too, or it would lie about
      // what the saved file actually contains.
      setSlideImages(cleanSlides.map(() => null));
      setStatus("Fișierul .pptx a fost regenerat (fără diagrame — acestea se generează doar la o generare nouă).");
    } catch (err: any) {
      setStatus(err.message);
    } finally {
      setSaving(false);
    }
  }

  const slideIndex = selected - 1;
  const current = selected > 0 && selected <= slides.length ? slides[slideIndex] : null;
  const currentFit = current ? fits[slideIndex] : null;
  const untouched = !!(serverFit && currentFit && serverFit[slideIndex]);

  const canvasKind: "cover" | "content" | "closing" =
    selected === 0 ? "cover" : selected === closingIndex ? "closing" : "content";

  // What can be moved on the slide currently open. The closing slide has
  // nothing: every word on it is written by the harness (see
  // SlideElement's comment).
  const arrangeable: SlideElement[] =
    canvasKind === "cover"
      ? ["title", "subtitle"]
      : canvasKind === "content" && current
      ? slideImages[slideIndex]
        ? ["body", "diagram"]
        : ["body"]
      : [];
  // A selection made on another slide must not leak onto this one — the
  // cover's "Titlu" is not an element of a content slide.
  const activeElement =
    selectedElement && arrangeable.includes(selectedElement) ? selectedElement : null;
  const activeBox = activeElement ? elementBox(activeElement) : null;

  const slideCount = slides.length;
  const countOutOfRange = slideCount < L.slides_min || slideCount > L.slides_max;

  return (
    <div className="editor presentation-editor">
      <div className="deck-summary">
        <span>
          Temă <strong>{t.label}</strong>
        </span>
        <span>
          Font <strong>{L.font}</strong>, text <strong>{L.body_font_size}pt</strong>
        </span>
        <span className={countOutOfRange ? "hint-error" : undefined}>
          <strong>{slideCount}</strong> slide-uri (stil: {L.slides_min}–{L.slides_max})
        </span>
        <span>
          {L.include_closing_slide ? "cu" : "fără"} slide final · {L.show_slide_numbers ? "cu" : "fără"} numerotare ·{" "}
          {L.include_notes ? "cu" : "fără"} notițe
        </span>
      </div>

      <div className="slide-canvas-wrap">
        <div className="slide-thumb-rail">
          <button
            type="button"
            className={`slide-thumb ${selected === 0 ? "active" : ""}`}
            onClick={() => setSelected(0)}
          >
            <SlideCanvas
              kind="cover"
              layout={L}
              theme={t}
              title={title}
              subtitle={subtitle}
              outlineBoxes={outlineBoxes}
              limits={limits}
              interactive={false}
            />
            <span className="slide-thumb-caption">Titlu</span>
          </button>

          {slides.map((slide, i) => (
            <div
              key={i}
              draggable
              onDragStart={() => setDragIndex(i)}
              onDragOver={(e) => e.preventDefault()}
              onDrop={() => handleDrop(i)}
              onDragEnd={() => setDragIndex(null)}
              className={`slide-thumb ${selected === i + 1 ? "active" : ""} ${dragIndex === i ? "dragging" : ""} ${
                fits[i]?.overflows ? "overflowing" : ""
              }`}
              onClick={() => setSelected(i + 1)}
            >
              <SlideCanvas
                kind="content"
                layout={L}
                theme={t}
                title={title}
                subtitle={subtitle}
                slide={slide}
                fit={fits[i]}
                diagram={slideImages[i]}
                index={i + 1}
                total={slides.length}
                limits={limits}
                interactive={false}
              />
              <span className="slide-thumb-caption">
                {i + 1}. {slide.heading || "(fără titlu)"}
              </span>
              <div className="slide-thumb-actions">
                <button
                  type="button"
                  className="slide-thumb-move"
                  title="Mută mai sus"
                  disabled={i === 0}
                  onClick={(e) => {
                    e.stopPropagation();
                    moveSlide(i, i - 1);
                  }}
                >
                  ↑
                </button>
                <button
                  type="button"
                  className="slide-thumb-move"
                  title="Mută mai jos"
                  disabled={i === slides.length - 1}
                  onClick={(e) => {
                    e.stopPropagation();
                    moveSlide(i, i + 1);
                  }}
                >
                  ↓
                </button>
                <button
                  type="button"
                  className="slide-thumb-move"
                  title="Dublează slide-ul"
                  onClick={(e) => {
                    e.stopPropagation();
                    duplicateSlide(i);
                  }}
                >
                  ⧉
                </button>
                <button
                  type="button"
                  className="slide-thumb-move"
                  title="Șterge slide-ul"
                  onClick={(e) => {
                    e.stopPropagation();
                    removeSlide(i);
                  }}
                >
                  ×
                </button>
              </div>
            </div>
          ))}

          <button type="button" className="slide-thumb slide-thumb-add" onClick={addSlide}>
            + Slide
          </button>

          {L.include_closing_slide && (
            <button
              type="button"
              className={`slide-thumb ${selected === closingIndex ? "active" : ""}`}
              onClick={() => setSelected(closingIndex)}
            >
              <SlideCanvas
                kind="closing"
                layout={L}
                theme={t}
                title={title}
                subtitle={subtitle}
                outlineBoxes={outlineBoxes}
                limits={limits}
                interactive={false}
              />
              <span className="slide-thumb-caption">Final</span>
            </button>
          )}
        </div>

        <div
          className="slide-canvas-main"
          // Focusable only while arranging, which is what lets the arrow
          // keys nudge the selected box without stealing them from the
          // textareas the rest of the time.
          tabIndex={arrangeMode ? 0 : undefined}
          onKeyDown={arrangeMode ? handleArrangeKey : undefined}
        >
          <div className="arrange-bar">
            <button
              className={
                arrangeMode ? "button-small arrange-toggle arrange-toggle-on" : "button-secondary button-small arrange-toggle"
              }
              onClick={toggleArrange}
            >
              {arrangeMode ? "✥ Aranjare pornită" : "✥ Aranjează pozițiile"}
            </button>
            {!arrangeMode ? (
              <span className="hint">
                Click pe text = editare. Pornește aranjarea ca să muți și să redimensionezi casetele,
                ca în PowerPoint.
              </span>
            ) : arrangeable.length === 0 ? (
              <span className="hint">
                Slide-ul final e scris de aplicație — nu are casete de mutat. Alege slide-ul de titlu
                sau un slide de conținut.
              </span>
            ) : (
              <>
                <span className="hint">
                  Trage caseta ca să o muți, pătrățelele ca să o redimensionezi. Săgețile o mișcă fin
                  (cu Shift — mai mult).
                </span>
                {activeElement && activeBox && (
                  <span className="arrange-readout">
                    {ELEMENT_LABELS[activeElement]} · {formatBox(activeBox)}
                  </span>
                )}
                {activeElement && (
                  <button
                    className="button-secondary button-small"
                    onClick={() => resetElementBox(activeElement)}
                  >
                    Resetează caseta
                  </button>
                )}
                <button className="button-secondary button-small" onClick={resetSlideBoxes}>
                  Resetează slide-ul
                </button>
              </>
            )}
          </div>

          <SlideCanvas
            kind={canvasKind}
            layout={L}
            theme={t}
            title={title}
            subtitle={subtitle}
            slide={current || undefined}
            fit={currentFit || undefined}
            diagram={current ? slideImages[slideIndex] : null}
            index={current ? selected : undefined}
            total={slides.length}
            interactive
            editingField={editing}
            outlineBoxes={outlineBoxes}
            limits={limits}
            innerRef={canvasRef}
            arrange={
              arrangeMode && arrangeable.length > 0
                ? { selected: activeElement, onBegin: beginDrag }
                : undefined
            }
            onActivate={setEditing}
            onBlur={() => setEditing(null)}
            onEdit={handleEdit}
          />
          <p className="hint slide-canvas-hint">
            {arrangeMode ? (
              <>
                Pozițiile sunt în inch, exact ca în fișier, și se salvează cu prezentarea. „Resetează”
                readuce caseta la stilul casei.
              </>
            ) : (
              <>
                Click pe orice text din slide pentru a-l edita. <code>**text**</code> = îngroșat,{" "}
                <code>*text*</code> = înclinat — exact ca în fișierul .pptx.
              </>
            )}
          </p>
        </div>
      </div>

      {current && currentFit && (
        <div className="slide-detail">
          <div className="slide-detail-head">
            <h3>
              Slide {selected} din {slides.length}
            </h3>
            <span className={currentFit.overflows ? "hint-error" : "hint"}>
              {currentFit.overflows
                ? `Text prea mult: nu încape nici la ${currentFit.body_pt}pt, va depăși marginea slide-ului. Scoate o idee sau scurtează-le.`
                : currentFit.body_pt < L.body_font_size
                ? `Textul va fi micșorat automat la ${currentFit.body_pt}pt (din ${L.body_font_size}pt) ca să încapă${
                    slideImages[slideIndex] ? " lângă diagramă" : ""
                  }.`
                : `Textul încape la mărimea normală, ${currentFit.body_pt}pt.${untouched ? " Exact ca în fișierul salvat." : ""}`}
            </span>
          </div>

          <div className="field">
            <label>Titlul slide-ului</label>
            <input value={current.heading} onChange={(e) => updateSlide(slideIndex, { heading: e.target.value })} />
            {currentFit.heading_pt < L.geometry.content.header.size_pt && (
              <p className="hint">
                Titlu lung — va fi micșorat la {currentFit.heading_pt}pt (din {L.geometry.content.header.size_pt}pt) ca
                să încapă în banda colorată.
              </p>
            )}
          </div>

          <div className="field">
            <label>
              Idei pe slide — {current.bullets.length}{" "}
              {current.bullets.length < L.bullets_min || current.bullets.length > L.bullets_max ? (
                <span className="hint-error">(stilul cere {L.bullets_min}–{L.bullets_max})</span>
              ) : (
                <span className="hint">(stilul cere {L.bullets_min}–{L.bullets_max})</span>
              )}
            </label>
            {current.bullets.map((bullet, bi) => (
              <div className="bullet-edit-row" key={bi}>
                <span className="bullet-edit-index">{bi + 1}</span>
                <textarea
                  rows={2}
                  value={bullet}
                  placeholder="Scrie o idee, într-o propoziție completă"
                  onChange={(e) => updateBullet(slideIndex, bi, e.target.value)}
                />
                <span className="bullet-edit-count">{plainText(bullet).length}</span>
                <div className="bullet-edit-actions">
                  <button
                    type="button"
                    className="slide-thumb-move"
                    title="Mută mai sus"
                    disabled={bi === 0}
                    onClick={() => moveBullet(slideIndex, bi, bi - 1)}
                  >
                    ↑
                  </button>
                  <button
                    type="button"
                    className="slide-thumb-move"
                    title="Mută mai jos"
                    disabled={bi === current.bullets.length - 1}
                    onClick={() => moveBullet(slideIndex, bi, bi + 1)}
                  >
                    ↓
                  </button>
                  <button
                    type="button"
                    className="slide-thumb-move"
                    title="Șterge ideea"
                    onClick={() => removeBullet(slideIndex, bi)}
                  >
                    ×
                  </button>
                </div>
              </div>
            ))}
            <button type="button" className="button-secondary button-small" onClick={() => addBullet(slideIndex)}>
              + Idee
            </button>
          </div>

          {L.include_notes && (
            <div className="field">
              <label>Notițe pentru profesor (nu apar pe slide)</label>
              <textarea
                rows={2}
                value={current.notes || ""}
                onChange={(e) => updateSlide(slideIndex, { notes: e.target.value })}
              />
            </div>
          )}
        </div>
      )}

      {selected === 0 && (
        <div className="slide-detail">
          <div className="field">
            <label>Titlul prezentării</label>
            <textarea rows={2} value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div className="field">
            <label>Subtitlu (apare și pe slide-ul final)</label>
            <input value={subtitle} onChange={(e) => setSubtitle(e.target.value)} />
          </div>
        </div>
      )}

      <div className="button-row">
        <button onClick={handleSave} disabled={saving || !path}>
          {saving ? "Se regenerează..." : "Regenerează .pptx"}
        </button>
        {dirty && <span className="hint settings-dirty">modificări nesalvate</span>}
      </div>

      <FollowUpPanel
        context={refineContext}
        artifact={() => ({ outline: currentOutline() })}
        onApply={(artifact) => {
          if (artifact.outline) applyOutline(artifact.outline, artifact.slide_map);
        }}
        placeholder="Ex: slide 3 e prea greu pentru clasa a II-a · adaugă un slide despre reciclare · scurtează toate punctele"
      />

      <ArtifactSource
        value={currentOutline()}
        onApply={(parsed) => applyOutline(parsed)}
        hint={
          'Exact obiectul salvat în fișier: titlu, subtitlu, slide-uri (heading / bullets / notes) și, dacă ai mutat ceva, pozițiile casetelor în inch ("boxes"). Îl poți edita aici, copia, sau lipi altul în loc.'
        }
      />

      <ExportActions artifact={{ path, displayPath: display, kind: "presentation" }} status={status} />
    </div>
  );
}
