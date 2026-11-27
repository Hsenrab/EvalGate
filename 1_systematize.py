"""Step 1: run ASSERT systematization for taxonomy review before generating tests."""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys
from typing import Any, Callable

import yaml

from demo_support import DemoError, load_config, load_json, numbered_output_path, resolve_env, run_assert


def load_systematization_config(config_path: Path) -> tuple[dict[str, Any], Path]:
    config = load_config(config_path)
    config_dir = config_path.resolve().parent
    output_value = config.pop("output_folder", None)
    if not isinstance(output_value, str) or not output_value.strip():
        raise DemoError("output_folder must be a non-empty path")
    output_folder = numbered_output_path(
        config_dir / resolve_env(output_value, "config.output_folder"), "taxonomy"
    )
    behavior = config.get("behavior")
    if not isinstance(behavior, dict):
        raise DemoError("behavior must be an object")

    # Text files keep the policy and application context reviewable outside JSON.
    for file_key, target, key in (
        ("behavior_file", behavior, "description"),
        ("context_file", config, "context"),
    ):
        file_value = config.pop(file_key, None)
        if file_value is not None:
            if key in target:
                raise DemoError(f"Specify only one of {key} or {file_key}")
            if not isinstance(file_value, str) or not file_value.strip():
                raise DemoError(f"{file_key} must be a non-empty path")
            path = config_dir / file_value
            if not path.is_file():
                raise DemoError(f"Referenced {file_key} does not exist: {path}")
            target[key] = path.read_text(encoding="utf-8")
        if not isinstance(target.get(key), str) or not target[key].strip():
            raise DemoError(f"{key} must be non-empty text or use {file_key}")
    if not isinstance(behavior.get("name"), str) or not behavior["name"].strip():
        raise DemoError("behavior.name must be non-empty text")
    pipeline = config.get("pipeline")
    if not isinstance(pipeline, dict) or set(pipeline) != {"systematize"} or not isinstance(pipeline["systematize"], dict):
        raise DemoError("pipeline must contain only systematize settings")
    if "save_dir" in pipeline["systematize"]:
        raise DemoError("Systematization paths are selected by the demo folder conventions")
    unknown = set(config) - {"behavior", "context", "pipeline"}
    if unknown:
        raise DemoError(f"Unsupported config field(s): {', '.join(sorted(unknown))}")
    return config, output_folder


def systematize(
    config_path: Path,
    runner: Callable[[Path], subprocess.CompletedProcess[str]] = run_assert,
) -> Path:
    config, output_folder = load_systematization_config(config_path)
    if output_folder.exists():
        raise DemoError(f"Output destination already exists: {output_folder}")
    output_folder.mkdir(parents=True)
    print(f"Systematization output: {output_folder}", flush=True)
    native_path = output_folder / "assert-systematize.yaml"
    native = {
        "suite": output_folder.name,
        "behavior": config["behavior"],
        "context": config["context"],
        "artifacts_root": str(output_folder.parent),
        "results_dir": str(output_folder.parent),
        "pipeline": {"systematize": config["pipeline"]["systematize"]},
    }
    native_path.write_text(yaml.safe_dump(native, sort_keys=False), encoding="utf-8")

    # ASSERT researches the behavior, then converts it into a structured taxonomy.
    completed = runner(native_path)
    if completed.returncode != 0:
        raise DemoError(
            f"ASSERT systematization failed with exit code {completed.returncode}: "
            f"{(completed.stderr or completed.stdout or '').strip() or 'see ASSERT diagnostics above'}"
        )
    load_json(output_folder / "systematization.json", "systematization")
    load_json(output_folder / "taxonomy.json", "taxonomy")
    return output_folder


def main() -> int:
    parser = argparse.ArgumentParser(description="Systematize a behavior with ASSERT")
    parser.add_argument("--config", required=True, type=Path, help="Path to JSON config")
    args = parser.parse_args()
    try:
        output = systematize(args.config)
    except (DemoError, OSError) as exc:
        print(f"Systematization failed: {exc}", file=sys.stderr)
        return 1
    print(f"Review taxonomy.json in {output} before generating tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
