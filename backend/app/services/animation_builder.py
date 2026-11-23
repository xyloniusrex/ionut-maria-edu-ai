import re

_DISALLOWED_PATTERNS = [
    # Tags with a src/href that could reach the network: drop the whole
    # element (open tag, any inline content, close tag) — not just the
    # opening tag — so no attribute text or orphan close tag is left
    # dangling as visible text in the rendered page.
    re.compile(r"<script\b[^>]*\bsrc\s*=[^>]*>.*?</script\s*>", re.IGNORECASE | re.DOTALL),
    re.compile(r"<link\b[^>]*>", re.IGNORECASE),
    re.compile(r"<iframe\b[^>]*>.*?</iframe\s*>", re.IGNORECASE | re.DOTALL),
    re.compile(r"<object\b[^>]*>.*?</object\s*>", re.IGNORECASE | re.DOTALL),
    re.compile(r"<embed\b[^>]*>", re.IGNORECASE),
    re.compile(r"\son\w+\s*=\s*\"[^\"]*\"", re.IGNORECASE),
    re.compile(r"\son\w+\s*=\s*'[^']*'", re.IGNORECASE),
    re.compile(r"\son\w+\s*=\s*[^\s>]+", re.IGNORECASE),
]


def sanitize_animation_html(raw: str) -> str:
    """Best-effort cleanup of model-generated HTML before it is shown in a
    sandboxed iframe. This is not a hardened sanitizer — it only strips the
    obvious ways of reaching out to the network or running inline event
    handlers outside of <script> tags. The iframe is rendered with
    sandbox="allow-scripts" (no allow-same-origin, no allow-top-navigation),
    so even a missed edge case cannot read cookies, access the parent page,
    or navigate the app.
    """
    html = raw.strip()

    # Strip markdown code fences if the model ignored instructions.
    if html.startswith("```"):
        html = re.sub(r"^```[a-zA-Z]*\n?", "", html)
        html = re.sub(r"```$", "", html.strip())

    for pattern in _DISALLOWED_PATTERNS:
        html = pattern.sub("", html)

    return html.strip()
