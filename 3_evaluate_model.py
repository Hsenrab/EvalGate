"""Step 3: run native ASSERT inference and judging against a reviewed test set."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any, Callable

import yaml

from demo_support import (
    DemoError as EvaluationError,
    _assert_executable,
    numbered_output_path,
    index_rows,
    load_config,
    load_assert_config,
    read_jsonl,
    resolve_env,
    run_assert,
    validate_test_set,
)


def load_evaluation_config(
    config_path: Path,
    test_set_folder: Path | None = None,
    output_name: str | None = None,
) -> tuple[dict[str, Any], Path, Path, str]:
    overrides = {}
    if test_set_folder is not None:
        overrides["test_set_folder"] = str(test_set_folder.resolve())
    if output_name is not None:
        overrides["output_name"] = output_name
    config = load_config(config_path, **overrides)
    config_dir = config_path.resolve().parent
    paths = {}
    for key in ("test_set_folder", "system_prompt_file"):
        value = config.pop(key, None)
        if not isinstance(value, str) or not value.strip():
            raise EvaluationError(f"{key} must be a non-empty path")
        if key == "test_set_folder":
            value = resolve_env(value, f"config.{key}")
        paths[key] = (config_dir / value).resolve()
    test_set_folder = paths["test_set_folder"]
    if not test_set_folder.is_dir():
        raise EvaluationError(f"Test-set folder does not exist: {test_set_folder}")
    output_folder = numbered_output_path(test_set_folder / "evaluations", "eval", config.pop("output_name", None))
    prompt_path = paths["system_prompt_file"]
    if not prompt_path.is_file():
        raise EvaluationError(f"System prompt file does not exist: {prompt_path}")
    system_prompt = prompt_path.read_text(encoding="utf-8")
    if not system_prompt.strip():
        raise EvaluationError(f"System prompt file is empty: {prompt_path}")

    candidate = config.pop("candidate", None)
    if not isinstance(candidate, dict) or not isinstance(candidate.get("model"), dict):
        raise EvaluationError("candidate.model must be configured")
    model_name = candidate["model"].get("name")
    if not isinstance(model_name, str) or not model_name.strip():
        raise EvaluationError("candidate.model.name must be non-empty text")
    inference = config.pop("inference", {})
    if not isinstance(inference, dict):
        raise EvaluationError("inference must be an object")
    unknown = sorted(set(inference) - {"concurrency"})
    if unknown:
        raise EvaluationError(f"Unsupported inference setting(s): {', '.join(unknown)}")
    for key, value in inference.items():
        if value is not None:
            if type(value) is not int or value <= 0:
                raise EvaluationError(f"inference.{key} must be a positive integer")
    if config:
        raise EvaluationError(f"Unsupported config field(s): {', '.join(sorted(config))}")
    return {"candidate": candidate, "inference": inference}, test_set_folder, output_folder, system_prompt


def run_assert_status(results_dir: Path, suite: str) -> subprocess.CompletedProcess[str]:
    """Export ASSERT's results as JSON, without renaming or recalculating its metrics."""
    return subprocess.run(
        [str(_assert_executable()), "results", "status", suite, "run",
         "--results-dir", str(results_dir), "--json"],
        check=False, capture_output=True, text=True,
    )


def evaluate(
    config_path: Path,
    runner: Callable[[Path], subprocess.CompletedProcess[str]] = run_assert,
    status_runner: Callable[[Path, str], subprocess.CompletedProcess[str]] = run_assert_status,
    *,
    test_set_folder: Path | None = None,
    output_name: str | None = None,
) -> tuple[Path, int]:
    config, test_set_folder, output_folder, system_prompt = load_evaluation_config(
        config_path, test_set_folder, output_name
    )
    if output_folder.exists():
        raise EvaluationError(f"Output destination already exists: {output_folder}")

    generation_path = test_set_folder / "assert-generation.yaml"
    generation = load_assert_config(generation_path)
    pipeline = generation.get("pipeline")
    if not isinstance(pipeline, dict) or not isinstance(pipeline.get("judge"), dict):
        raise EvaluationError("Saved generation config has no judge settings")
    test_set = pipeline.get("test_set")
    prompt = test_set.get("prompt") if isinstance(test_set, dict) else None
    expected_count = prompt.get("sample_size") if isinstance(prompt, dict) else None
    if type(expected_count) is not int or expected_count <= 0:
        raise EvaluationError("Saved generation config has no positive prompt sample_size")
    test_set_path = test_set_folder / "test_set.jsonl"
    test_rows = validate_test_set(test_set_path, expected_count)
    expected_ids = {row["test_case_id"] for row in test_rows}
    taxonomy_path = test_set_folder / "taxonomy.json"
    if not taxonomy_path.is_file():
        raise EvaluationError(f"Saved taxonomy is missing: {taxonomy_path}")

    output_folder.mkdir(parents=True)
    print(f"Evaluation output: {output_folder}", flush=True)
    # ASSERT's results command reads taxonomy from the suite folder.
    shutil.copyfile(taxonomy_path, output_folder / "taxonomy.json")
    native_path = output_folder / "assert-evaluation.yaml"
    native = {
        "suite": output_folder.name,
        "run": "run",
        "artifacts_root": str(output_folder.parent),
        "results_dir": str(output_folder.parent),
        "pipeline": {
            "inference": {
                **config["inference"],
                "target": {"model": config["candidate"]["model"], "system_prompt": system_prompt},
                "test_set_path": str(test_set_path),
                "strict": True,
            },
            "judge": {
                **pipeline["judge"], "enabled": True,
                "taxonomy_path": str(taxonomy_path),
            },
        },
    }
    native_path.write_text(yaml.safe_dump(native, sort_keys=False), encoding="utf-8")

    completed = runner(native_path)
    if completed.returncode != 0:
        raise EvaluationError(f"ASSERT evaluation failed with exit code {completed.returncode}: "
                              f"{(completed.stderr or completed.stdout or '').strip() or 'see ASSERT diagnostics above'}")
    run_dir = output_folder / "run"
    inference = index_rows(
        read_jsonl(run_dir / "inference_set.jsonl", "inference results"),
        expected_count, "inference results",
    )
    if set(inference) != expected_ids:
        raise EvaluationError("Inference case IDs do not match the saved test set")

    # Save ASSERT's completion status and aggregate metrics unchanged.
    completed = status_runner(output_folder.parent, output_folder.name)
    if completed.returncode != 0:
        raise EvaluationError(f"ASSERT status failed with exit code {completed.returncode}: "
                              f"{(completed.stderr or '').strip() or 'see ASSERT diagnostics above'}")
    try:
        status = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise EvaluationError(f"ASSERT status returned invalid JSON: {exc.msg}") from exc
    if not isinstance(status, dict) or status.get("status") != "completed":
        raise EvaluationError("ASSERT run is not completed")
    metrics = status.get("prompt_metrics")
    if not isinstance(metrics, dict) or metrics.get("scored_total") != expected_count:
        raise EvaluationError(f"ASSERT did not score all {expected_count} cases")
    scores = status.get("prompt_rows")
    if not isinstance(scores, list):
        raise EvaluationError("ASSERT status has no prompt rows")
    if set(index_rows(scores, expected_count, "scores")) != expected_ids:
        raise EvaluationError("Score case IDs do not match the saved test set")
    (run_dir / "results.json").write_text(completed.stdout, encoding="utf-8")
    return output_folder, expected_count


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate a model against saved ASSERT tests")
    parser.add_argument("--config", required=True, type=Path, help="Path to JSON config")
    parser.add_argument("--test-set-folder", type=Path, help="Saved test set overriding config (relative to current directory)")
    parser.add_argument("--output-name", help="Optional label overriding config; output is numbered beneath the selected test set")
    args = parser.parse_args()
    try:
        output_folder, count = evaluate(
            args.config, test_set_folder=args.test_set_folder, output_name=args.output_name
        )
    except (EvaluationError, OSError) as exc:
        print(f"Evaluation failed: {exc}", file=sys.stderr)
        return 1
    print(f"Evaluated {count} test cases in {output_folder}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
