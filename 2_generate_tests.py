"""Step 2: generate ASSERT tests from a reviewed systematization folder."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any, Callable

import yaml

from run_support import (
    RunError as GenerationError,
    numbered_output_path,
    load_assert_config,
    load_config,
    load_json,
    resolve_env,
    run_assert,
    validate_test_set,
)


def load_generation_config(
    config_path: Path,
    systematization_folder: Path | None = None,
    output_name: str | None = None,
) -> tuple[dict[str, Any], Path, Path]:
    overrides = {}
    if systematization_folder is not None:
        overrides["systematization_folder"] = str(systematization_folder.resolve())
    if output_name is not None:
        overrides["output_name"] = output_name
    config = load_config(config_path, **overrides)
    config_dir = config_path.resolve().parent
    context_file = config.pop("context_file", None)
    if context_file is not None:
        if "context" in config:
            raise GenerationError("Specify only one of context or context_file")
        if not isinstance(context_file, str) or not context_file.strip():
            raise GenerationError("context_file must be a non-empty path")
        path = config_dir / context_file
        if not path.is_file():
            raise GenerationError(f"Referenced context_file does not exist: {path}")
        config["context"] = path.read_text(encoding="utf-8")
    if not isinstance(config.get("context"), str) or not config["context"].strip():
        raise GenerationError("context must be non-empty text or use context_file")
    source_value = config.pop("systematization_folder", None)
    if not isinstance(source_value, str) or not source_value.strip():
        raise GenerationError("systematization_folder must be a non-empty path")
    source_folder = (config_dir / resolve_env(source_value, "config.systematization_folder")).resolve()
    if not source_folder.is_dir():
        raise GenerationError(f"Systematization folder does not exist: {source_folder}")
    output_folder = numbered_output_path(source_folder / "test-sets", "set", config.pop("output_name", None))

    pipeline = config.get("pipeline")
    if not isinstance(pipeline, dict):
        raise GenerationError("pipeline must be an object")
    if set(pipeline) != {"test_set", "judge"} or not isinstance(pipeline.get("judge"), dict):
        raise GenerationError("pipeline must contain only test_set and judge settings")
    test_set = pipeline.get("test_set")
    if not isinstance(test_set, dict) or "scenario" in test_set:
        raise GenerationError("Only prompt-only test-set generation is supported")
    if "taxonomy_path" in test_set or "save_path" in test_set:
        raise GenerationError("Taxonomy and test-set paths are selected by the demo folder conventions")
    prompt = test_set.get("prompt")
    sample_size = prompt.get("sample_size") if isinstance(prompt, dict) else None
    if type(sample_size) is not int or sample_size <= 0:
        raise GenerationError("pipeline.test_set.prompt.sample_size must be a positive integer")
    if set(config) != {"context", "pipeline"}:
        raise GenerationError(f"Unsupported config field(s): {', '.join(sorted(set(config) - {'context', 'pipeline'}))}")
    return config, source_folder, output_folder


def generate(
    config_path: Path,
    runner: Callable[[Path], subprocess.CompletedProcess[str]] = run_assert,
    *,
    systematization_folder: Path | None = None,
    output_name: str | None = None,
) -> tuple[Path, int]:
    config, source_folder, output_folder = load_generation_config(
        config_path, systematization_folder, output_name
    )
    if output_folder.exists():
        raise GenerationError(f"Output destination already exists: {output_folder}")
    source = load_assert_config(source_folder / "assert-systematize.yaml")
    if not isinstance(source.get("behavior"), dict):
        raise GenerationError("Saved systematization config has no behavior")
    taxonomy_path = source_folder / "taxonomy.json"
    load_json(taxonomy_path, "reviewed taxonomy")
    output_folder.mkdir(parents=True)
    print(f"Generation output: {output_folder}", flush=True)
    # Preserve the reviewed taxonomy unchanged; never rerun systematization here.
    shutil.copyfile(taxonomy_path, output_folder / "taxonomy.json")
    # Keep the judge disabled in the native config until evaluation reuses it.
    native_path = output_folder / "assert-generation.yaml"
    native = {
        "suite": output_folder.name,
        "behavior": source["behavior"],
        "context": config["context"],
        "artifacts_root": str(output_folder.parent),
        "results_dir": str(output_folder.parent),
        "pipeline": {
            "test_set": {
                **config["pipeline"]["test_set"],
                "taxonomy_path": str(taxonomy_path),
            },
            "judge": {**config["pipeline"]["judge"], "enabled": False},
        },
    }
    native_path.write_text(yaml.safe_dump(native, sort_keys=False), encoding="utf-8")
    completed = runner(native_path)
    if completed.returncode != 0:
        raise GenerationError(
            f"ASSERT generation failed with exit code {completed.returncode}: "
            f"{(completed.stderr or completed.stdout or '').strip() or 'see ASSERT diagnostics above'}"
        )

    expected_count = config["pipeline"]["test_set"]["prompt"]["sample_size"]
    rows = validate_test_set(output_folder / "test_set.jsonl", expected_count)
    return output_folder, len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a reusable ASSERT test set")
    parser.add_argument("--config", required=True, type=Path, help="Path to JSON config")
    parser.add_argument("--systematization-folder", type=Path, help="Reviewed folder overriding config (relative to current directory)")
    parser.add_argument("--output-name", help="Optional label overriding config; output is numbered beneath the selected systematization")
    args = parser.parse_args()
    try:
        output_folder, count = generate(
            args.config, systematization_folder=args.systematization_folder,
            output_name=args.output_name,
        )
    except (GenerationError, OSError) as exc:
        print(f"Generation failed: {exc}", file=sys.stderr)
        return 1
    print(f"Generated {count} test cases in {output_folder}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
