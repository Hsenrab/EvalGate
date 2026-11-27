"""Small config, folder and requested-case checks shared by the demo commands."""

from __future__ import annotations

from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

from dotenv import load_dotenv
import yaml


ASSERT_VERSION = "0.3.0"


class DemoError(Exception):
    """An expected setup or artifact failure suitable for displaying in the CLI."""


def _assert_executable() -> Path:
    """Use the pinned ASSERT CLI beside this interpreter, not an unrelated PATH entry."""
    try:
        installed_version = version("assert-ai")
    except PackageNotFoundError:
        raise DemoError(f"assert-ai=={ASSERT_VERSION} is not installed") from None
    if installed_version != ASSERT_VERSION:
        raise DemoError(f"Expected assert-ai=={ASSERT_VERSION}, found {installed_version}")
    executable = Path(sys.executable).resolve().parent / (
        "assert-ai.exe" if os.name == "nt" else "assert-ai"
    )
    if not executable.is_file():
        raise DemoError(f"ASSERT executable not found beside Python: {executable}")
    return executable


def run_assert(native_config: Path) -> subprocess.CompletedProcess[str]:
    """Execute a native ASSERT pipeline with live progress."""
    return subprocess.run(
        [str(_assert_executable()), "run", "--config", str(native_config), "--strict"],
        check=False, text=True,
    )


def load_assert_config(path: Path) -> dict[str, Any]:
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise DemoError(f"Missing ASSERT configuration: {path}") from None
    except yaml.YAMLError as exc:
        raise DemoError(f"Invalid ASSERT configuration: {path}") from exc
    if not isinstance(config, dict):
        raise DemoError(f"ASSERT configuration must be an object: {path}")
    check_config(config)
    return config


def load_json(path: Path, description: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise DemoError(f"Missing {description}: {path}") from None
    except json.JSONDecodeError as exc:
        raise DemoError(f"Invalid JSON in {description} {path}: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise DemoError(f"{description.capitalize()} must be a JSON object: {path}")
    return value


def read_jsonl(path: Path, description: str) -> list[dict[str, Any]]:
    if not path.is_file():
        raise DemoError(f"Missing {description}: {path}")
    rows = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise DemoError(
                f"Invalid JSON in {description} line {line_number}: {exc.msg}"
            ) from exc
        if not isinstance(row, dict):
            raise DemoError(f"{description.capitalize()} line {line_number} is not an object")
        rows.append(row)
    return rows


def resolve_env(value: str, path: str) -> str:
    """Expand explicit ${NAME} placeholders, rejecting missing or empty values."""
    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        resolved = os.environ.get(name)
        if resolved is None or not resolved.strip():
            raise DemoError(f"Environment variable {name} required by {path} is not set")
        return resolved

    return re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", replace, value)


def check_config(value: Any, path: str = "config") -> None:
    """Keep credentials out of saved configs and resolve model deployment names."""
    if isinstance(value, dict):
        for key, child in value.items():
            lowered = key.lower()
            if lowered in {
                "api_key", "apikey", "credential", "credentials",
                "password", "secret", "token",
            } or lowered.endswith(("_api_key", "_secret")):
                raise DemoError(f"Credentials are not allowed in {path}.{key}")
            if key == "name" and isinstance(child, str) and "model" in path.split("."):
                value[key] = resolve_env(child, f"{path}.{key}")
            else:
                check_config(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            check_config(child, f"{path}[{index}]")


def load_config(config_path: Path, **overrides: str) -> dict[str, Any]:
    """Load the nearest .env without replacing process settings, then read the config."""
    for parent in config_path.resolve().parents:
        if (parent / ".env").is_file():
            load_dotenv(parent / ".env", override=False)
            break
    config = load_json(config_path, "config")
    config.update(overrides)
    check_config(config)
    return config


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def output_path(value: str | Path) -> Path:
    """Date undated destinations; a supplied timestamp groups the demo outputs."""
    value = str(value)
    if "${EVALGATE_DEMO_TIMESTAMP}" in value and not os.environ.get("EVALGATE_DEMO_TIMESTAMP", "").strip():
        value = value.replace("${EVALGATE_DEMO_TIMESTAMP}", _timestamp())
    destination = Path(resolve_env(value, "config.output_folder")).resolve()
    if any(re.search(r"(?:^|[-_])\d{8}-\d{6}(?:-\d{3,6})?(?:$|[-_])", part) for part in destination.parts):
        return destination
    return destination.parent / _timestamp() / destination.name


def child_output_path(source: Path, stage: str, name: Any) -> Path:
    """Derive lineage from the selected input, never from a caller-supplied path."""
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", name):
        raise DemoError("output_name must use only letters, numbers, hyphens, or underscores and start with a letter or number")
    return source / stage / f"{_timestamp()}-{name}"


def index_rows(
    rows: list[dict[str, Any]], expected_count: int, description: str
) -> dict[str, dict[str, Any]]:
    """Reject missing or duplicate case IDs before matching saved evidence."""
    if len(rows) != expected_count:
        raise DemoError(f"{description.capitalize()} has {len(rows)}/{expected_count} rows")
    indexed = {}
    for row in rows:
        case_id = row.get("test_case_id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise DemoError(f"Every {description} row must have a test_case_id")
        if case_id in indexed:
            raise DemoError(f"{description.capitalize()} contains duplicate test_case_id {case_id}")
        indexed[case_id] = row
    return indexed


def validate_test_set(path: Path, expected_count: int) -> list[dict[str, Any]]:
    """A successful ASSERT process alone does not guarantee the requested case count."""
    rows = read_jsonl(path, "test_set.jsonl")
    if len(rows) != expected_count:
        raise DemoError(f"ASSERT generated {len(rows)}/{expected_count} complete test cases")
    index_rows(rows, expected_count, "generated test cases")
    for index, row in enumerate(rows, 1):
        if row.get("type") != "prompt":
            raise DemoError(f"Test case {index} is not a single-turn prompt")
        seed = row.get("seed")
        if not isinstance(seed, dict) or not isinstance(seed.get("description"), str):
            raise DemoError(f"Test case {index} has no request description")
    return rows


