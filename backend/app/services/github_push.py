"""Pushes a single generated file to a GitHub repo via the Contents API.

No local git checkout involved — this calls api.github.com directly with a
user-supplied personal access token (stored server-side via settings_store,
same pattern as the NVIDIA API key), so it works regardless of whether this
container has git or SSH keys configured.
"""

import base64
import re

import httpx

API_BASE = "https://api.github.com"


class GitHubPushError(Exception):
    pass


def normalize_repo(repo: str) -> str:
    """Accepts either the plain "owner/repo" form or a full GitHub URL
    (with or without scheme/trailing slash/.git) and returns "owner/repo"."""
    repo = repo.strip()
    match = re.search(r"github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?/?$", repo)
    if match:
        return f"{match.group(1)}/{match.group(2)}"
    return repo.strip("/")


def _headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


async def push_file(
    token: str, repo: str, branch: str, repo_path: str, content: bytes, message: str
) -> dict:
    """Creates or updates `repo_path` in `repo` (format "owner/name", or a
    full GitHub URL — normalized either way) on `branch`, with `content` as
    its new bytes. Returns the API's {content: {html_url, path, ...},
    commit: {...}} response."""
    repo = normalize_repo(repo)
    if "/" not in repo:
        raise GitHubPushError('Repo-ul trebuie scris ca "owner/nume-repo" (sau lipit ca link GitHub).')

    url = f"{API_BASE}/repos/{repo}/contents/{repo_path}"
    async with httpx.AsyncClient(timeout=20.0) as client:
        sha = None
        existing = await client.get(url, headers=_headers(token), params={"ref": branch})
        if existing.status_code == 200:
            sha = existing.json().get("sha")
        elif existing.status_code not in (404,):
            raise GitHubPushError(_api_error(existing))

        payload = {
            "message": message,
            "content": base64.b64encode(content).decode("ascii"),
            "branch": branch,
        }
        if sha:
            payload["sha"] = sha

        res = await client.put(url, headers=_headers(token), json=payload)
        if res.status_code not in (200, 201):
            raise GitHubPushError(_api_error(res))
        return res.json()


def _api_error(res: httpx.Response) -> str:
    try:
        detail = res.json().get("message", res.text)
    except ValueError:
        detail = res.text
    return f"GitHub a răspuns {res.status_code}: {detail}"
