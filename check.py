"""
Check the project before you trust a change.

Run it with:  uv run check.py

It prints one PASS or FAIL line for each of four checks, and names files only,
never what is inside them. It ends with exit code 1 if any check fails.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# The same patterns as the key check in the G.U.I.D.E. workflow.
KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_-]{30}|AQ\.[0-9A-Za-z_-]{30}|lsv2_[a-z]{2}_")

# Joined from two parts, so that this file does not contain the word itself.
FORBIDDEN_HOSTNAME = "local" + "host"


def project_files() -> list[Path]:
    """
    List tracked files, and new files that Git does not ignore.

    .env is ignored by Git, so it is never listed. It is also skipped by name,
    so it is never opened even if someone adds it to Git by mistake.
    """
    output = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, capture_output=True, check=True,
    ).stdout.decode("utf-8")
    files = [ROOT / name for name in output.split("\0") if name]
    return sorted({f for f in files if f.is_file() and f.name != ".env"})


def is_application_code(path: Path) -> bool:
    """app.py, check.py, and everything in src/ and templates/."""
    parts = path.relative_to(ROOT).parts
    return parts[0] in ("app.py", "check.py", "src", "templates")


def find_broken_python(files: list[Path]) -> list[Path]:
    """Return the Python files that do not compile. Writes nothing to disk."""
    broken = []
    for path in files:
        try:
            compile(path.read_bytes(), str(path), "exec")
        except (SyntaxError, ValueError):
            broken.append(path)
    return broken


def find_key_like_text(files: list[Path]) -> list[Path]:
    """Return the files that contain something shaped like an API key."""
    return [f for f in files if KEY_PATTERN.search(f.read_text("utf-8", errors="ignore"))]


def find_forbidden_hostname(files: list[Path]) -> list[Path]:
    """Return the files that contain the forbidden hostname, in any mix of capitals."""
    return [f for f in files if FORBIDDEN_HOSTNAME in f.read_text("utf-8", errors="ignore").lower()]


def run_offline_tests() -> tuple[bool, str]:
    """Run pytest without live tests. Return whether it passed, and its last line."""
    env = {name: value for name, value in os.environ.items() if name != "RUN_LIVE"}
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--tb=no"],
        cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    lines = [line.strip("= ") for line in result.stdout.splitlines() if line.strip()]
    return result.returncode == 0, lines[-1] if lines else "pytest printed nothing"


def report(passed: bool, name: str, note: str = "") -> bool:
    """Print one PASS or FAIL line."""
    print(f"{'PASS' if passed else 'FAIL'}  {name}{': ' + note if note else ''}", flush=True)
    return passed


def names(files: list[Path]) -> str:
    return ", ".join(f.relative_to(ROOT).as_posix() for f in files)


def main() -> int:
    files = project_files()
    python_files = [f for f in files if f.suffix == ".py"]

    broken = find_broken_python(python_files)
    results = [report(not broken, "all Python files compile", names(broken) or f"{len(python_files)} files")]

    tests_passed, summary = run_offline_tests()
    results.append(report(tests_passed, "offline tests pass", summary))

    with_keys = find_key_like_text(files)
    results.append(report(not with_keys, "no key-like text in project files", names(with_keys)))

    with_hostname = find_forbidden_hostname([f for f in files if is_application_code(f)])
    results.append(report(not with_hostname, "no forbidden hostname in application code", names(with_hostname)))

    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
