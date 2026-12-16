"""Runs every check of the project. A phase is complete only when this passes.

    python scripts/verify.py              all checks
    python scripts/verify.py backend      format, lint, migrations and tests of the API
    python scripts/verify.py frontend     format, lint, types and tests of the website
    python scripts/verify.py e2e          the complete workflow in a real browser

Needs Docker, Node.js 22 and Python 3.11 or newer. Development data is never changed: tests use
their own database, and the browser tests use a separate copy of the system that is removed again.
"""

import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
COMPOSE = ["docker", "compose"]
E2E = [*COMPOSE, "-p", "expertbridge-e2e"]
E2E += ["-f", "docker-compose.yml", "-f", "docker-compose.e2e.yml"]


class StepFailed(Exception):
    pass


def run(title: str, command: list[str], folder: Path = ROOT) -> None:
    print(f"\n=== {title}", flush=True)
    started = time.monotonic()
    program = shutil.which(command[0])
    if program is None:
        raise StepFailed(f"{title}: '{command[0]}' is not installed")
    code = subprocess.run([program, *command[1:]], cwd=folder, check=False).returncode
    if code != 0:
        raise StepFailed(f"{title} (exit code {code})")
    print(f"--- ok, {time.monotonic() - started:.0f} s", flush=True)


def backend() -> None:
    run("Build the backend image", [*COMPOSE, "build", "--quiet", "migrate"])

    def inside(title: str, *command: str) -> None:
        run(title, [*COMPOSE, "run", "--rm", "migrate", *command])

    inside("Backend lint", "ruff", "check", ".")
    inside("Backend format", "ruff", "format", "--check", ".")
    inside("Migrations apply", "alembic", "upgrade", "head")
    inside("Migrations match the models", "alembic", "check")
    inside("Backend tests", "pytest")


def _install_frontend() -> None:
    if not (FRONTEND / "node_modules").is_dir():
        run("Install frontend packages", ["npm", "ci"], FRONTEND)


def frontend() -> None:
    _install_frontend()
    run("Frontend lint", ["npm", "run", "lint"], FRONTEND)
    run("Frontend format", ["npm", "run", "format:check"], FRONTEND)
    run("Frontend types", ["npm", "run", "typecheck"], FRONTEND)
    run("Frontend tests", ["npm", "test"], FRONTEND)


def e2e(keep: bool = False) -> None:
    _install_frontend()
    # Holds only the downloaded search model, and is shared with the development setup.
    run("Prepare the model folder", ["docker", "volume", "create", "expertbridge-models"])
    run("Remove an earlier test system", [*E2E, "down", "--volumes", "--remove-orphans"])
    try:
        run("Build the test system", [*E2E, "build", "--quiet", "migrate", "frontend"])
        run("Start the test system", [*E2E, "up", "--detach", "--wait"])
        run("Load demo data", [*E2E, "exec", "-T", "backend", "python", "-m", "app.seed"])
        run("Browser tests", ["npm", "run", "test:e2e"], FRONTEND)
    except StepFailed:
        subprocess.run([*E2E, "logs", "--tail", "40", "backend", "worker"], cwd=ROOT, check=False)
        raise
    finally:
        if keep:
            print("\nThe test system is still running at http://localhost:3100")
        else:
            run("Remove the test system", [*E2E, "down", "--volumes"])


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("parts", nargs="*", metavar="backend|frontend|e2e")
    parser.add_argument("--keep", action="store_true", help="leave the test system running")
    args = parser.parse_args()
    parts = args.parts or ["backend", "frontend", "e2e"]
    if unknown := set(parts) - {"backend", "frontend", "e2e"}:
        parser.error(f"unknown part: {', '.join(sorted(unknown))}")

    try:
        if not (ROOT / ".env").exists():
            run("Create .env", [sys.executable, "scripts/setup.py"])
        if "backend" in parts:
            backend()
        if "frontend" in parts:
            frontend()
        if "e2e" in parts:
            e2e(args.keep)
    except StepFailed as problem:
        print(f"\nFAILED: {problem}", flush=True)
        return 1
    print(f"\nPASSED: {', '.join(parts)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
