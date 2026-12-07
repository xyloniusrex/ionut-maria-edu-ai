/**
 * The drag arithmetic, checked.
 *
 * `slideArrange.ts` is pure functions over numbers, and it is the part of
 * the editor where being subtly wrong is invisible until a teacher opens
 * the .pptx — so it is the one part worth asserting rather than clicking.
 * Written against no test framework on purpose: the repo has none, and a
 * file that runs under plain node is cheaper to keep working than a
 * runner nobody else uses.
 *
 *     npm run test:arrange
 *
 * The "keeps the anchored edge" cases at the bottom are regressions: the
 * first version clamped the finished rectangle onto the slide, which
 * meant dragging the east edge past the right margin started pulling the
 * west edge along with it.
 */

import { applyDrag, clampBox, formatBox, nudgeBox, resolveBox } from "./slideArrange";

const limits = { slideW: 13.333, slideH: 7.5, minIn: 0.5 };
let fails = 0;
function eq(name: string, got: unknown, want: unknown) {
  const g = JSON.stringify(got), w = JSON.stringify(want);
  if (g !== w) { fails++; console.log("FAIL", name, "got", g, "want", w); }
  else console.log("ok  ", name, g);
}

const box = { x: 2, y: 2, w: 5, h: 3 };

eq("move right/down snaps", applyDrag(box, "move", 1.02, 0.49, limits), { x: 3, y: 2.5, w: 5, h: 3 });
eq("move cannot leave left edge", applyDrag(box, "move", -99, 0, limits), { x: 0, y: 2, w: 5, h: 3 });
eq("move cannot leave right edge", applyDrag(box, "move", 99, 0, limits), { x: 8.333, y: 2, w: 5, h: 3 });
eq("move cannot leave bottom", applyDrag(box, "move", 0, 99, limits), { x: 2, y: 4.5, w: 5, h: 3 });
eq("resize east grows", applyDrag(box, "e", 1, 0, limits), { x: 2, y: 2, w: 6, h: 3 });
eq("resize east clamped to slide", applyDrag(box, "e", 99, 0, limits), { x: 2, y: 2, w: 11.333, h: 3 });
eq("resize west moves x and shrinks w", applyDrag(box, "w", 1, 0, limits), { x: 3, y: 2, w: 4, h: 3 });
eq("resize west stops at min, never inverts", applyDrag(box, "w", 99, 0, limits), { x: 6.5, y: 2, w: 0.5, h: 3 });
eq("resize north stops at min", applyDrag(box, "n", 99, 99, limits), { x: 2, y: 4.5, w: 5, h: 0.5 });
eq("resize se corner", applyDrag(box, "se", 1, 1, limits), { x: 2, y: 2, w: 6, h: 4 });
eq("resize nw corner", applyDrag(box, "nw", 0.5, 0.5, limits), { x: 2.5, y: 2.5, w: 4.5, h: 2.5 });
eq("zero drag is identity", applyDrag(box, "move", 0, 0, limits), box);

eq("clamp oversize", clampBox({ x: -5, y: -5, w: 99, h: 99 }, limits), { x: 0, y: 0, w: 13.333, h: 7.5 });
eq("clamp tiny", clampBox({ x: 1, y: 1, w: 0, h: 0 }, limits), { x: 1, y: 1, w: 0.5, h: 0.5 });

eq("resolve: no override keeps default", resolveBox(undefined, box, limits), box);
eq("resolve: partial override merges", resolveBox({ x: 1.5 }, box, limits), { x: 1.5, y: 2, w: 5, h: 3 });
eq("resolve: bad override clamped", resolveBox({ y: 99 }, box, limits), { x: 2, y: 4.5, w: 5, h: 3 });

eq("nudge step", nudgeBox(box, 1, 0, false, limits), { x: 2.05, y: 2, w: 5, h: 3 });
eq("nudge big step", nudgeBox(box, 0, -1, true, limits), { x: 2, y: 1.75, w: 5, h: 3 });
eq("format", formatBox(box), '2.00″ / 2.00″ · 5.00 × 3.00″');


// Added after the first run caught an east-resize that dragged the west edge.
eq("east resize keeps west edge", applyDrag(box, "e", 99, 0, limits).x, 2);
eq("south resize keeps north edge", applyDrag(box, "s", 99, 99, limits), { x: 2, y: 2, w: 5, h: 5.5 });
eq("ne corner keeps west and bottom", applyDrag(box, "ne", 99, -99, limits), { x: 2, y: 0, w: 11.333, h: 5 });
eq("sw corner keeps east and top", applyDrag(box, "sw", -99, 99, limits), { x: 0, y: 2, w: 7, h: 5.5 });

// Throwing rather than `process.exit`: node still exits non-zero on an
// uncaught error, and this file stays checkable by the app's own tsconfig
// (which has no node types, and should not need them for one line).
if (fails > 0) throw new Error(`${fails} assertion(s) failed`);
console.log("\nALL PASS");
