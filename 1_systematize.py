"""Step 1: run ASSERT systematization for taxonomy review before generating tests."""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys
from typing import Any, Callable

import yaml

from run_support import RunError, load_config, load_json, numbered_output_path, resolve_env, run_assert


def load_systematization_config(config_path: Path) -> tuple[dict[str, Any], Path]:
    config = load_config(config_path)
    config_dir = config_path.resolve().parent
    output_value = config.pop("output_folder", None)
    if not isinstance(output_value, str) or not output_value.strip():
        raise RunError("output_folder must be a non-empty path")
    output_folder = numbered_output_path(
        config_dir / resolve_env(output_value, "config.output_folder"), "taxonomy"
    )
    behavior = config.get("behavior")
    if not isinstance(behavior, dict):
        raise RunError("behavior must be an object")

    behavior_file = config.pop("behavior_file", None)
    if behavior_file is not None:
        if "description" in behavior:
            raise RunError("Specify only one of description or behavior_file")
        if not isinstance(behavior_file, str) or not behavior_file.strip():
            raise RunError("behavior_file must be a non-empty path")
        path = config_dir / behavior_file
        if not path.is_file():
            raise RunError(f"Referenced behavior_file does not exist: {path}")
        behavior["description"] = path.read_text(encoding="utf-8")
    if not isinstance(behavior.get("description"), str) or not behavior["description"].strip():
        raise RunError("description must be non-empty text or use behavior_file")
    if not isinstance(behavior.get("name"), str) or not behavior["name"].strip():
        raise RunError("behavior.name must be non-empty text")
    pipeline = config.get("pipeline")
    if not isinstance(pipeline, dict) or set(pipeline) != {"systematize"} or not isinstance(pipeline["systematize"], dict):
        raise RunError("pipeline must contain only systematize settings")
    if "save_dir" in pipeline["systematize"]:
        raise RunError("Systematization paths are selected by the demo folder conventions")
    unknown = set(config) - {"behavior", "pipeline"}
    if unknown:
        raise RunError(f"Unsupported config field(s): {', '.join(sorted(unknown))}")
    return config, output_folder


def systematize(
    config_path: Path,
    runner: Callable[[Path], subprocess.CompletedProcess[str]] = run_assert,
) -> Path:
    config, output_folder = load_systematization_config(config_path)
    if output_folder.exists():
        raise RunError(f"Output destination already exists: {output_folder}")
    output_folder.mkdir(parents=True)
    print(f"Systematization output: {output_folder}", flush=True)
    native_path = output_folder / "assert-systematize.yaml"
    native = {
        "suite": output_folder.name,
        "behavior": config["behavior"],
        "artifacts_root": str(output_folder.parent),
        "results_dir": str(output_folder.parent),
        "pipeline": {"systematize": config["pipeline"]["systematize"]},
    }
    native_path.write_text(yaml.safe_dump(native, sort_keys=False), encoding="utf-8")

    # ASSERT researches the behavior, then converts it into a structured taxonomy.
    completed = runner(native_path)
    if completed.returncode != 0:
        raise RunError(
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
    except (RunError, OSError) as exc:
        print(f"Systematization failed: {exc}", file=sys.stderr)
        return 1
    print(f"Review taxonomy.json in {output} before generating tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
