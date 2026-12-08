"""Offline checks for the model finder's judgement (no network).

    docker compose exec backend python tests/model_finder.py

Same convention as tests/no_timeouts.py: plain python, exits non-zero on
failure. Covers what decides a recommendation — grading an answer,
ranking the passers, skipping non-chat models, naming failures — since a
wrong call there silently changes the model every generation uses.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import openai  # noqa: E402
import httpx  # noqa: E402

from app.services import model_finder as mf  # noqa: E402

failures = 0


def check(name: str, cond: bool, got=None) -> None:
    global failures
    print(("ok  " if cond else "FAIL"), name, "" if cond else got)
    failures += 0 if cond else 1


def q(options, correct, question="Ana are 7 mere și primește 5. Câte mere are?", explanation="Adunăm."):
    return json.dumps({"question": question, "options": options, "correct_index": correct, "explanation": explanation})


# --- grading one answer to "7 + 5"
check("correct answer works", mf._grade(q(["12 mere", "11 mere", "13 mere"], 0), 7, 5)[0] == "works")
check("wrong marked answer", mf._grade(q(["11 mere", "12 mere", "13 mere"], 0), 7, 5)[0] == "wrong_answer")
check("12 inside 112 is not 12", mf._grade(q(["112", "11", "13"], 0), 7, 5)[0] == "wrong_answer")
check("two options with the answer", mf._grade(q(["12", "12 mere", "13"], 0), 7, 5)[0] == "wrong_answer")
check("index out of range", mf._grade(q(["12", "11"], 5), 7, 5)[0] == "broken_output")
check("one option only", mf._grade(q(["12"], 0), 7, 5)[0] == "broken_output")
check("not JSON", mf._grade("nu știu", 7, 5)[0] == "broken_output")
check("diacritics detected", mf._grade(q(["12", "11"], 0), 7, 5)[2] is True)
check(
    "no diacritics detected",
    mf._grade(
        q(["12", "11"], 0, question="Ana are 7 mere si primeste 5. Cate mere are?", explanation="Adunam."), 7, 5
    )[2] is False,
)

# --- ranking
def m(i, verdict="works", secs=5.0, reasoning=100, tools=True, dia=True):
    return {"id": i, "verdict": verdict, "task_seconds": secs, "reasoning_chars": reasoning,
            "supports_tools": tools, "diacritics": dia}

def cat(*ids, fallback=()):
    return [{"id": i, **({"fallback": True} if i in fallback else {})} for i in ids]

curated = cat("cur/a", "cur/b", "cur/c")
found = {x["id"]: x for x in [
    m("cur/a", secs=6, reasoning=1500), m("cur/b", secs=7, reasoning=500),
    m("cur/c", verdict="hangs"), m("tiny/coder", secs=1.9, reasoning=0),
]}
r = mf._recommend(found, {}, curated)
check("fast unvetted model not recommended over vetted", r["default"] == "cur/a", r)
check("fallback = least reasoning, not the default", r["fallback"] == "cur/b", r)
r = mf._recommend(found, {"default": "cur/b", "fallback": "cur/a"}, curated)
check("previous default and fallback kept while they pass", r == {"default": "cur/b", "fallback": "cur/a"}, r)
r = mf._recommend({**found, "cur/a": m("cur/a", verdict="thinks_too_long")}, {"default": "cur/a"}, curated)
check("previous default dropped when it fails", r["default"] == "cur/b", r)
r = mf._recommend({"tiny/coder": found["tiny/coder"]}, {}, curated)
check("unvetted recommended only when no vetted passes", r["default"] == "tiny/coder", r)
r = mf._recommend({"x": m("x", dia=False), "y": m("y", tools=False)}, {}, cat("x", "y"))
check("no diacritics / no tools never recommended", r == {"default": "", "fallback": ""}, r)

# The live incident: Lightning default, Ultra marked fallback, Bolt (4B,
# no reasoning) wrong in the previous probe but lucky in this one.
live = {x["id"]: x for x in [
    {**m("lightning", secs=6.4, reasoning=1357), "history": ["works", "works"]},
    {**m("bolt", secs=1.2, reasoning=0), "history": ["wrong_answer", "works"]},
    {**m("ultra", secs=5.5, reasoning=758), "history": ["works", "works"]},
]}
cats = cat("lightning", "bolt", "ultra", fallback=("ultra",))
r = mf._recommend(live, {}, cats)
check("marked fallback wins over 'least reasoning'", r == {"default": "lightning", "fallback": "ultra"}, r)
r = mf._recommend(live, {}, cat("lightning", "bolt", "ultra"))
check("untrusted newcomer (failed last probe) not promoted", r["fallback"] == "ultra", r)
r = mf._recommend({**live, "lightning": {**live["lightning"], "verdict": "thinks_too_long"}}, {"default": "lightning"}, cat("lightning", "bolt", "ultra"))
check("default replaced by a trusted model, not the lucky one", r["default"] == "ultra", r)
check("only untrusted alternatives: fallback stays on the default rather than the lucky model",
      r["fallback"] == "ultra", r)
step = {**m("step", secs=9, reasoning=600), "history": ["works", "works"]}
r = mf._recommend({**live, "lightning": {**live["lightning"], "verdict": "thinks_too_long"}, "step": step},
                  {"default": "lightning"}, cat("lightning", "bolt", "ultra", "step", fallback=("ultra",)))
r2 = mf._recommend(live, {"default": "lightning", "fallback": "bolt"}, cats)
check("a stored bad fallback is replaced by the marked one", r2["fallback"] == "ultra", r2)
check("fallback differs from default when a trusted alternative exists", r == {"default": "ultra", "fallback": "step"}, r)
check("trusted: no history / one entry / passed last time",
      mf._trusted({}) and mf._trusted({"history": ["works"]}) and mf._trusted({"history": ["works", "works"]})
      and not mf._trusted({"history": ["wrong_answer", "works"]}))

# --- candidate filter
live = ["nvidia/nv-embedqa-mistral-7b-v2", "nvidia/nvclip", "nvidia/llama-3.1-nemoguard-8b-topic-control",
        "nvidia/nemotron-3.5-content-safety", "fastino/gliner2-pii", "bigcode/starcoder2-15b",
        "nvidia/nemotron-3-ultra-550b-a55b", "mistralai/mistral-large-4-1t-a52b"]
check("non-chat models skipped", mf.candidates(live) == ["mistralai/mistral-large-4-1t-a52b", "nvidia/nemotron-3-ultra-550b-a55b"],
      mf.candidates(live))

# --- naming failures
req = httpx.Request("POST", "https://x")
def status(code):
    return openai.APIStatusError("x", response=httpx.Response(code, request=req), body=None)
check("timeout = hangs", mf._classify_error(TimeoutError())[0] == "hangs")
check("404 = unavailable, no account id", mf._classify_error(status(404)) [0] == "unavailable"
      and "account" not in mf._classify_error(status(404))[1])
check("503 = busy", mf._classify_error(status(503))[0] == "busy")
check("400 = not chat", mf._classify_error(status(400))[0] == "not_chat")

print("ALL PASS" if not failures else f"{failures} FAILED")
sys.exit(1 if failures else 0)
