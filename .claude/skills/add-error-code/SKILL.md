---
name: add-error-code
description: Add a new structured error code (what/why/how) to the IonutMaria educational harness's error taxonomy.
---

# Adding an error code

Every user-facing failure in this harness carries a stable `code` plus
three Romanian strings: `what` happened, `why` it likely happened, and
`how` to fix it — defined in `backend/app/errors.py`. This is what lets the
UI show a teacher something actionable instead of a bare exception string,
and what lets anyone debugging grep for a stable identifier instead of
pattern-matching free text.

## First: check you actually need a new code

Read the full existing catalog before adding one — a new code that
duplicates an existing failure mode just fragments the taxonomy:

```bash
docker exec edu-ai-backend python -c "
from app import errors
for code, spec in sorted(errors._REGISTRY.items()):
    print(f'{code}: {spec.what}')
"
```

As of this writing: `E_AUTH_MISSING`, `E_IDLE_TIMEOUT`, `E_EMPTY_RESPONSE`,
`E_UPSTREAM_ERROR`, `E_UNKNOWN_SKILL`, `E_UNKNOWN_PLUGIN`, `E_JSON_PARSE`,
`E_ANIMATION_SPEC`, `E_SANDBOX_REJECTED`, `E_SANDBOX_TIMEOUT`,
`E_SANDBOX_FAILED`, `E_SAVE_FAILED`, `E_PLUGIN_NOT_CONFIGURED`,
`E_PLUGIN_UPSTREAM_ERROR`, `E_UNKNOWN` (generic catch-all — raising this
directly from new code is almost always wrong; it exists for exceptions
nobody's mapped yet).

## Steps

1. **Add the `ErrorSpec` constant** to `backend/app/errors.py`, in the
   catalog section at the bottom of the file:

```python
E_YOUR_NEW_CODE = ErrorSpec(
    code="E_YOUR_NEW_CODE",
    what="<one Romanian sentence: what happened, past tense, teacher-facing>",
    why="<one Romanian sentence: the most likely cause — be specific, this is the whole point>",
    how="<one Romanian sentence: the concrete next action — a Settings field to check, a button to click, a different model to try>",
)
```
Naming convention: `E_` + loud, specific, English SCREAMING_SNAKE_CASE —
match the granularity of existing codes (one code per genuinely distinct
*cause*, not one per raise site — e.g. the three sandbox codes exist
because "rejected before running" / "ran too long" / "failed while
running" need different `how` advice, not because there are three call
sites).

2. **Raise it at the right place.** Find the `try`/`except` that currently
   either lets a generic exception propagate or raises a bare
   `ValueError`/`Exception`, and raise `HarnessError(E_YOUR_NEW_CODE,
   detail=str(original_exception))` instead — `detail` is for the raw
   technical string (stack trace fragment, API error body), never
   duplicate it into `what`/`why`/`how`. `HarnessError` subclasses
   `ValueError`, so it flows through any existing `except ValueError`
   handling unchanged — you're narrowing what gets raised, not what gets
   caught.

   If the failure is inside a `Plugin.after_save` (not something that
   raises up through `generate.py`), return
   `PluginResult(ok=False, detail=..., code=E_YOUR_NEW_CODE.code)` instead
   — plugins report failure by return value, not by raising.

3. **Verify the shape comes back over real HTTP.** Trigger the failure
   deliberately and confirm the response carries all four fields:

```bash
# generic pattern — adapt the request to whatever triggers your new code
curl -s -X POST localhost:8000/api/<route> -H "Content-Type: application/json" -d '<a request that triggers it>'
# expect: {"code":"E_YOUR_NEW_CODE","what":"...","why":"...","how":"...","detail":"..."}
```

   For an SSE (`/api/generate/stream`) error, look for a line with
   `"phase":"error"` (or `"phase":"save_error"` / `"phase":"plugin_result"`
   with `"ok":false`) carrying the same four fields merged in.

4. **No frontend change is needed** — `ErrorBlock` (in
   `frontend/src/components/ErrorBlock.tsx`) renders any `{code, what,
   why, how, detail?}` object generically, used by both `PreviewPane.tsx`
   (generation errors) and `ExportActions.tsx` (plugin failures).

## Common mistakes

- Writing `what`/`why`/`how` generically enough to apply to any error —
  defeats the purpose. "De ce: a apărut o problemă" is not a `why`; "De
  ce: modelul a fost încărcat prea mult înainte de a răspunde, iar
  timeout-ul din Setări e prea mic pentru asta" is.
- Putting the raw exception text into `what` instead of `detail` — `what`
  should read the same every time this code fires; the variable part
  belongs in `detail`.
- Forgetting `HarnessError` subclasses `ValueError`, not `Exception` —
  don't add a bare `except HarnessError` where an `except ValueError`
  already exists upstream; it'll never be reached.
