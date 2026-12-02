"""Runs deterministically-generated Python (matplotlib) in a throwaway,
resource-limited sandbox and returns the resulting file's bytes — animated
GIFs for the `animatie` skill, static PNGs for `prezentare`'s per-slide
diagrams.

Threat model: the input is generated code attempting a narrow, specific
drawing task, not a human deliberately crafting an exploit — but it is
still untrusted code (even when a template produced it deterministically,
the data filling that template came from a model), so this applies several
independent, layered mitigations:

  - an AST denylist rejecting imports/builtins with no legitimate use here
    (os, subprocess, socket, requests, eval, open, ...)
  - a dedicated unprivileged OS user ("sandbox", created in the Dockerfile)
  - hard CPU/memory/process-count/output-size limits via `prlimit`
  - a wall-clock timeout that kills the whole process group
  - a throwaway working directory, deleted whether the run succeeds or not
  - a stripped-down environment (no NVIDIA_API_KEY or other app secrets)

This is deliberately NOT the same as VM-level isolation (gVisor, Firecracker,
a separate container with --net=none): that would need either a privileged
capability (CAP_SYS_ADMIN, to unshare a network namespace) or mounting the
Docker socket into this container, both of which would weaken the backend
container's own security boundary by more than this sandbox gains. Network
access by the sandboxed script is therefore not blocked at the kernel level —
only the standard-library/common-package paths to it are denied by the AST
check. Good enough for a trusted, single-user local dev tool; never expose
this backend to the internet (see README).
"""

import ast
import base64
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

OUTPUT_FILENAME = "output.gif"
MAX_SOURCE_LEN = 20_000
TIME_LIMIT_SECONDS = 25
MEMORY_LIMIT_BYTES = 1536 * 1024 * 1024
MAX_OUTPUT_BYTES = 15 * 1024 * 1024

# Diagrams are static images, not animations, so their sandbox run is
# shorter and smaller by nature — still generous relative to what a single
# matplotlib savefig() actually needs.
IMAGE_OUTPUT_FILENAME = "output.png"
IMAGE_TIME_LIMIT_SECONDS = 15
IMAGE_MAX_OUTPUT_BYTES = 5 * 1024 * 1024

_DISALLOWED_MODULES = {
    "os", "sys", "subprocess", "socket", "shutil", "requests", "urllib",
    "http", "ftplib", "smtplib", "ctypes", "multiprocessing", "threading",
    "importlib", "pathlib", "glob", "pickle", "marshal", "code", "pty",
    "asyncio", "signal", "resource", "sysconfig", "platform", "inspect",
}
_DISALLOWED_NAMES = {"__import__", "eval", "exec", "open", "compile", "input", "exit", "quit", "breakpoint"}


class SandboxError(ValueError):
    pass


def strip_code_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text[3:]
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    return text.strip()


def _check_ast(source: str) -> None:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise SandboxError(f"Codul Python generat are o eroare de sintaxă: {exc}") from exc

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in _DISALLOWED_MODULES:
                    raise SandboxError(f"Import interzis în sandbox: „{root}”.")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in _DISALLOWED_MODULES:
                raise SandboxError(f"Import interzis în sandbox: „{root}”.")
        elif isinstance(node, ast.Name) and node.id in _DISALLOWED_NAMES:
            raise SandboxError(f"Funcție interzisă în sandbox: „{node.id}”.")


def _run_in_sandbox(source: str, output_filename: str, time_limit: int, max_output_bytes: int) -> bytes:
    """Executes `source` in the sandbox; returns the bytes of whatever it
    wrote to `output_filename` in its working directory. The sandbox
    directory is always removed afterwards ("kill the sandbox"), whether
    the run succeeded, failed, or timed out."""
    source = strip_code_fences(source)
    if not source.strip():
        raise SandboxError("Nu a fost generat niciun cod Python.")
    if len(source) > MAX_SOURCE_LEN:
        raise SandboxError("Codul generat este prea lung.")
    _check_ast(source)

    workdir = Path(tempfile.mkdtemp(prefix="sandbox-"))
    script_path = workdir / "script.py"
    output_path = workdir / output_filename
    try:
        script_path.write_text(source, encoding="utf-8")
        # workdir is owned by root (created by this process); the sandbox
        # user still needs to read the script and write the output into it.
        workdir.chmod(0o777)
        script_path.chmod(0o644)

        # Privileges must drop (su) BEFORE prlimit applies --nproc: rlimits
        # on process count are checked against the acting UID, and root
        # already owns far more than any reasonable limit system-wide —
        # applying it while still root makes `su` itself fail to fork.
        # Running prlimit from inside the sandbox user's own shell counts it
        # against that (near-idle) user instead.
        # OPENBLAS/OMP threads count against --nproc too (Linux counts
        # threads as processes for this rlimit) — numpy's BLAS backend
        # spawns one per core by default, which alone can approach a tight
        # nproc limit before the script does anything. Forcing single
        # threaded math libs avoids that false failure; these scripts are
        # far too small to need parallel linear algebra anyway.
        inner = (
            f"cd {shlex.quote(str(workdir))} && "
            f"MPLBACKEND=Agg OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 "
            f"prlimit "
            f"--cpu={time_limit} --as={MEMORY_LIMIT_BYTES} --nproc=48 "
            f"--core=0 --fsize={max_output_bytes} -- "
            f"python3 {shlex.quote(str(script_path))}"
        )
        try:
            proc = subprocess.run(
                ["su", "-s", "/bin/sh", "sandbox", "-c", inner],
                cwd=workdir,
                env={"PATH": "/usr/local/bin:/usr/bin:/bin"},
                timeout=time_limit + 10,
                capture_output=True,
            )
        except subprocess.TimeoutExpired as exc:
            raise SandboxError("Codul generat a durat prea mult și a fost întrerupt.") from exc

        if proc.returncode != 0:
            stderr = proc.stderr.decode("utf-8", errors="replace").strip()[-2000:]
            raise SandboxError(f"Codul generat a eșuat la execuție:\n{stderr}")

        if not output_path.exists():
            raise SandboxError(f"Codul nu a produs fișierul așteptat ({output_filename}).")

        data = output_path.read_bytes()
        if not data:
            raise SandboxError("Fișierul produs este gol.")
        if len(data) > max_output_bytes:
            raise SandboxError("Fișierul generat este prea mare.")
        return data
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def run_animation_code(source: str) -> bytes:
    """Executes `source` in the sandbox; returns the produced GIF's bytes."""
    return _run_in_sandbox(source, OUTPUT_FILENAME, TIME_LIMIT_SECONDS, MAX_OUTPUT_BYTES)


def run_image_code(source: str) -> bytes:
    """Executes `source` in the sandbox; returns the produced PNG's bytes —
    same isolation as `run_animation_code`, shorter time/size limits since
    a static diagram is far cheaper to render than an animation."""
    return _run_in_sandbox(source, IMAGE_OUTPUT_FILENAME, IMAGE_TIME_LIMIT_SECONDS, IMAGE_MAX_OUTPUT_BYTES)


def gif_data_uri(data: bytes) -> str:
    return "data:image/gif;base64," + base64.b64encode(data).decode("ascii")


def png_data_uri(data: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")
