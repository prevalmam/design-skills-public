"""Run both regression suites in separate interpreters."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    failed = []
    for name in ("html-tool-design", "technical-table-design"):
        print(f"== {name} ==", flush=True)
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "-m", "unittest",
             "discover", "-s", "tests", "-v"],
            cwd=ROOT / name,
        )
        if result.returncode:
            failed.append(name)
    if failed:
        print("Failed:", ", ".join(failed), file=sys.stderr)
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
