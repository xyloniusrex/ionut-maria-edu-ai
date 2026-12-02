---
name: add-content-skill
description: Add a new content-generation skill (a new "type of material" the teacher can generate, like lecție/quiz/animație) to the IonutMaria educational harness.
---

# Adding a content-generation skill

A "skill" is one self-contained generation recipe: a prompt, sampling
params, and the logic to turn raw model output into something savable and
something the UI can render. The registry lives in `backend/app/skills/`.
Adding one needs exactly one new file plus one line of registration — no
other file in the repo changes.

## Before you start

Read `backend/app/skills/base.py` (the `Skill` dataclass) and one existing
skill close in shape to what you're building:
- Plain text output (no structure) → copy `backend/app/skills/lectie.py`.
- Structured JSON output (one fixed shape) → copy `backend/app/skills/quiz.py`
  (it also shows the optional `tool_schema` pattern — see step 4).
- Output needing a non-text file format → copy `backend/app/skills/prezentare.py`
  (renders to `.pptx` via `services/pptx_builder.py`) or `animatie.py`
  (runs generated content through the sandbox in `services/python_sandbox.py`).

**Never give a skill a way to supply or override the system prompt.** The
safety/pedagogy base prompt (`services/prompts.py`'s `base_system_prompt` +
`with_custom_style`) is a harness-level invariant applied once, outside
every skill, specifically so no skill — now or later — can weaken it. Don't
add a system-prompt field to `Skill` to "fix" this.

## Steps

1. **Pick an id** — short, lowercase, Romanian-friendly (e.g. `fisa_lucru`
   for a worksheet). This is the string the frontend's content-type picker
   sends as `content_type`, and the filename-naming segment on disk.

2. **Create `backend/app/skills/<id>.py`**:

```python
"""Skill: <one-line description of what this generates>."""

from ..services.prompts import grade_label
from .base import EditResult, FinalizeResult, Skill
from .registry import register


def _prompt(grade: int, subject: str, topic: str) -> str:
    return (
        f'<write the actual generation instructions here, in Romanian, '
        f'referencing {{topic}}/{{subject}}/{grade_label(grade)} as the '
        f'existing skills do>'
    )


async def _finalize(raw_text: str) -> FinalizeResult:
    # Plain text: just wrap it. For structured output, parse+validate here
    # (see quiz.py/prezentare.py for the JSON-extraction + error-code
    # pattern, animatie.py for the "validate a small spec, then render
    # deterministically" pattern).
    return FinalizeResult(ui_result={"kind": "text", "text": raw_text}, save_bytes=raw_text.encode("utf-8"))


def _apply_edit(payload: dict) -> EditResult:
    # Called when a teacher edits and re-saves this skill's result from
    # the UI. Mirror _finalize's shape.
    return EditResult(save_bytes=(payload.get("text") or "").encode("utf-8"))


register(
    Skill(
        id="<id>",
        label="<Romanian display label, e.g. 'Fișă de lucru'>",
        emoji="",  # bare-metal UI doesn't render skill emoji — fine to leave empty
        description="<one Romanian sentence, shown as a tooltip/hint in the picker>",
        kind="text",  # one of: "text" | "quiz" | "presentation" | "animation" — which
                       # frontend editor component mounts. Reuse an existing kind
                       # unless you're also adding a new editor component (rare —
                       # ask before doing this, it's a bigger change).
        extension="md",  # file extension used when saving to disk
        temperature=0.6,
        max_tokens=6144,
        prompt_builder=_prompt,
        finalize=_finalize,
        apply_edit=_apply_edit,
    )
)
```

3. **Register it** by adding the import to `backend/app/skills/__init__.py`'s
   first line (`from . import animatie, lectie, poveste, prezentare, quiz`
   — add your module to that list, alphabetically). This is the only edit
   to an existing file this whole process requires.

4. **Optional: structured output via tool-calling.** If your skill's output
   is one fixed JSON shape (not a union of templates), you can add a
   `tool_schema` (see `quiz.py`'s `TOOL_SCHEMA` for the exact format) and
   pass `tool_schema=TOOL_SCHEMA` into the `Skill(...)` call. This only
   takes effect for models `services/catalog.py` has empirically verified
   as tool-capable (`supports_tools: True`) — every other model
   transparently falls back to the free-text + `extract_json` path your
   `_finalize` already handles, so this is purely additive. **Do not**
   assume a model supports tools from its marketing/docs — NVIDIA's own
   model-card claims have been empirically wrong before (see the comment
   at the top of `catalog.py`). If you want to flip a model's
   `supports_tools` flag, verify it first: force `tool_choice` with a real
   tool schema against the live endpoint and check a tool call actually
   comes back (see `.claude/skills/add-error-code/SKILL.md`'s sibling
   verification style, or just ask — this is a quick docker-exec script).

5. **Verify — registration and basic shape** (no NVIDIA call needed):

```bash
docker exec edu-ai-backend python -c "
from app import skills
s = skills.get('<id>')
print(s.manifest())
import asyncio
print(asyncio.run(s.finalize('some raw model output text')))
"
```

6. **Verify — it shows up live**:

```bash
curl -s localhost:8000/api/skills | python3 -m json.tool
```
Your new skill should appear in the list — the frontend's content-type
`<select>` in `App.tsx` reads this endpoint directly and needs zero
changes to pick it up.

7. **Verify — real generation** (spends a small amount of NVIDIA quota —
   confirm with whoever's using this deployment before running against a
   shared account):

```bash
curl -s -N -X POST localhost:8000/api/generate/stream \
  -H "Content-Type: application/json" \
  -d '{"grade":2,"subject":"Matematică","topic":"<a real topic>","content_type":"<id>"}'
```
Confirm it reaches `{"phase":"done",...}` and the result's `kind` matches
what your `_finalize` returns.

## Common mistakes

- Forgetting the `.claude`-unrelated-but-real step: adding the import to
  `skills/__init__.py`. Without it, `register()` never runs and
  `skills.get('<id>')` raises `E_UNKNOWN_SKILL`.
- Reusing an existing skill `id` — the registry is a dict, so this silently
  replaces the earlier skill instead of erroring.
- Picking a `kind` with no matching frontend editor. The 4 valid values
  (`text`/`quiz`/`presentation`/`animation`) are exhaustive — `PreviewPane.tsx`
  has no fallback case, so an unmatched `kind` renders nothing.
