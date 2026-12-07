/**
 * The arithmetic behind dragging a box around a slide.
 *
 * Pure functions, separate from the editor component, for the same reason
 * `slideFit.ts` is: this is the part that has to be *right* — a drag that
 * lets a box leave the slide, or resize through itself, or land on a
 * fractional position the file then rounds differently, is a bug you only
 * notice in PowerPoint. The component owns pointer events; everything
 * here is numbers in, numbers out.
 *
 * Units are inches throughout, matching `pptx_builder.LAYOUT` — the
 * editor converts from pixels once, at the start of a drag, using the
 * canvas's measured width.
 */

import type { SlideBox } from "./api";

/** Which part of the frame is being dragged. The resize handles are named
 * by compass direction, so `handle.includes("w")` is literally "this drag
 * moves the west edge". */
export type DragHandle = "move" | "n" | "s" | "e" | "w" | "ne" | "nw" | "se" | "sw";

/** The eight resize handles, in the order they are rendered. */
export const RESIZE_HANDLES: DragHandle[] = ["nw", "n", "ne", "e", "se", "s", "sw", "w"];

export const HANDLE_CURSORS: Record<DragHandle, string> = {
  move: "move",
  n: "ns-resize",
  s: "ns-resize",
  e: "ew-resize",
  w: "ew-resize",
  ne: "nesw-resize",
  sw: "nesw-resize",
  nw: "nwse-resize",
  se: "nwse-resize",
};

/** The grid every dragged edge lands on, in inches.
 *
 * 0.05" is about 3.5px on a 760px canvas — fine enough that a drag feels
 * continuous, coarse enough that two boxes dragged to "the same" place
 * actually align, which is the whole point of having a grid at all. It is
 * also exactly the rounding `pptx_builder.box_override` applies, so the
 * number shown in the editor is the number written to the file. */
export const SNAP_IN = 0.05;

export interface SlideLimits {
  slideW: number;
  slideH: number;
  /** `layout.min_box_in` — the server's own floor, passed in rather than
   * duplicated here so the two can't drift. */
  minIn: number;
}

function snap(value: number): number {
  return Math.round(value / SNAP_IN) * SNAP_IN;
}

/** Rounded the way the backend rounds, so comparing a box against the one
 * that came back from a save never shows a phantom change. */
function tidy(box: SlideBox): SlideBox {
  const round = (v: number) => Math.round(v * 1000) / 1000;
  return { x: round(box.x), y: round(box.y), w: round(box.w), h: round(box.h) };
}

/** `box`, kept inside the slide and no smaller than the floor.
 *
 * Applied on every read of a stored override, not just after a drag: the
 * editor also lets the artifact's raw JSON be edited by hand and by the
 * follow-up agent, and a box typed in there has been through no handle.
 * Mirrors `pptx_builder.box_override`, which does the same on the way
 * into the file — this copy exists so the preview agrees with it. */
export function clampBox(box: SlideBox, limits: SlideLimits): SlideBox {
  const w = Math.max(limits.minIn, Math.min(limits.slideW, box.w));
  const h = Math.max(limits.minIn, Math.min(limits.slideH, box.h));
  return tidy({
    x: Math.max(0, Math.min(limits.slideW - w, box.x)),
    y: Math.max(0, Math.min(limits.slideH - h, box.y)),
    w,
    h,
  });
}

/** A stored override merged onto the house-style rectangle it replaces.
 *
 * A partial override — "just move it left", which is what a hand-written
 * `{"x": 1.2}` means — keeps the default for every field it leaves out,
 * exactly as the builder does. */
export function resolveBox(
  override: Partial<SlideBox> | undefined,
  fallback: SlideBox,
  limits: SlideLimits
): SlideBox {
  if (!override) return tidy(fallback);
  return clampBox({ ...fallback, ...override }, limits);
}

/** The box after a drag of (dxIn, dyIn) on `handle`, starting from the
 * box the drag began on.
 *
 * Two rules, both of which are what makes dragging feel like PowerPoint
 * rather than like a bug:
 *
 *  - always computed from the *start* box plus the total pointer delta,
 *    never from the previous frame. Accumulating per-frame deltas drifts,
 *    and a drag that overshoots the slide edge and comes back would
 *    otherwise not return to where it started.
 *  - a resize never moves the edge it is anchored to. Dragging the east
 *    edge past the right margin stops the east edge at the margin; it
 *    does not start pulling the west edge along, which is what a plain
 *    "fit the rectangle on the slide" clamp does once the box is as wide
 *    as the slide. The same rule caps a shrink at `minIn` instead of
 *    letting the box invert through itself.
 */
export function applyDrag(
  start: SlideBox,
  handle: DragHandle,
  dxIn: number,
  dyIn: number,
  limits: SlideLimits
): SlideBox {
  const { slideW, slideH, minIn } = limits;
  const clamp = (value: number, low: number, high: number) =>
    Math.max(low, Math.min(high, value));

  if (handle === "move") {
    return tidy({
      x: clamp(snap(start.x + dxIn), 0, slideW - start.w),
      y: clamp(snap(start.y + dyIn), 0, slideH - start.h),
      w: start.w,
      h: start.h,
    });
  }

  let { x, y, w, h } = start;

  if (handle.includes("w")) {
    // The east edge is the anchor: it stays exactly where it was, so the
    // width is whatever is left between it and the dragged west edge.
    const right = start.x + start.w;
    x = clamp(snap(start.x + dxIn), 0, right - minIn);
    w = right - x;
  } else if (handle.includes("e")) {
    w = clamp(snap(start.w + dxIn), minIn, slideW - start.x);
  }

  if (handle.includes("n")) {
    const bottom = start.y + start.h;
    y = clamp(snap(start.y + dyIn), 0, bottom - minIn);
    h = bottom - y;
  } else if (handle.includes("s")) {
    h = clamp(snap(start.h + dyIn), minIn, slideH - start.y);
  }

  return tidy({ x, y, w, h });
}

/** Arrow-key nudging: the same clamping as a drag, one step at a time.
 * Shift makes the step five times bigger, which is the difference between
 * "line this up" and "move this somewhere else". */
export function nudgeBox(
  box: SlideBox,
  dx: number,
  dy: number,
  big: boolean,
  limits: SlideLimits
): SlideBox {
  const step = SNAP_IN * (big ? 5 : 1);
  return clampBox({ ...box, x: box.x + dx * step, y: box.y + dy * step }, limits);
}

/** How a box reads in the arrange toolbar — inches to two decimals, the
 * unit PowerPoint's own position dialog uses. */
export function formatBox(box: SlideBox): string {
  const n = (v: number) => v.toFixed(2);
  return `${n(box.x)}″ / ${n(box.y)}″ · ${n(box.w)} × ${n(box.h)}″`;
}
