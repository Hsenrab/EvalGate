import hashlib
import importlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import yaml

evaluate_model = importlib.import_module("3_evaluate_model")


class EvaluateModelTests(unittest.TestCase):
    def create_inputs(self, root: Path) -> tuple[Path, Path]:
        taxonomy = root / "taxonomy-01"
        source = taxonomy / "test-sets" / "set-01"
        source.mkdir(parents=True)
        rows = [
            {"type": "prompt", "test_case_id": f"case-{i}", "seed": {"description": f"Request {i}"}}
            for i in (1, 2)
        ]
        (source / "test_set.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
        )
        (source / "taxonomy.json").write_text('{"behavior_categories":[]}', encoding="utf-8")
        (taxonomy / "taxonomy.json").write_bytes((source / "taxonomy.json").read_bytes())
        (source / "assert-generation.yaml").write_text(yaml.safe_dump({
            "pipeline": {
                "test_set": {"prompt": {"sample_size": 2}, "taxonomy_path": str((taxonomy / "taxonomy.json").resolve())},
                "judge": {"model": {"name": "azure/judge"}, "n": 1, "enabled": False},
            },
        }), encoding="utf-8")
        (root / "prompt.txt").write_text("Answer accurately.", encoding="utf-8")
        config_path = root / "evaluation.json"
        config_path.write_text(json.dumps({
            "test_set_folder": str(source.relative_to(root)),
            "system_prompt_file": "prompt.txt",
            "output_name": "candidate",
            "candidate": {"model": {"name": "azure/gpt5_series/candidate", "max_tokens": 1000}},
            "inference": {"concurrency": 1},
        }), encoding="utf-8")
        return config_path, source

    @staticmethod
    def tree_hash(path: Path) -> dict[str, str]:
        return {
            str(item.relative_to(path)): hashlib.sha256(item.read_bytes()).hexdigest()
            for item in path.rglob("*")
            if item.is_file() and "evaluations" not in item.relative_to(path).parts
        }

    @staticmethod
    def successful_runner(native_path: Path) -> subprocess.CompletedProcess[str]:
        native = yaml.safe_load(native_path.read_text())
        run = native_path.parent / "run"
        run.mkdir()
        (run / "config.yaml").write_bytes(native_path.read_bytes())
        (run / "manifest.json").write_text(json.dumps({
            "status": "completed", "stages": {"inference": "completed", "judge": "completed"},
        }), encoding="utf-8")
        (run / "inference_set.jsonl").write_text("".join(
            json.dumps({"test_case_id": f"case-{i}", "events": []}) + "\n" for i in (1, 2)
        ), encoding="utf-8")
        assert native["pipeline"]["judge"]["enabled"] is True
        return subprocess.CompletedProcess([], 0)

    @staticmethod
    def status_runner(results_dir: Path, suite: str) -> subprocess.CompletedProcess[str]:
        payload = {
            "suite_id": suite,
            "status": "completed",
            "path": str(results_dir / suite / "run"),
            "prompt_metrics": {"scored_total": 2, "target": "azure/gpt5_series/candidate"},
            "prompt_rows": [{"test_case_id": f"case-{i}"} for i in (1, 2)],
        }
        return subprocess.CompletedProcess([], 0, stdout=json.dumps(payload, indent=4) + "\n")

    def test_native_outputs_and_unchanged_results_export(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            config, source = self.create_inputs(Path(temp))
            before = self.tree_hash(source)
            output, count = evaluate_model.evaluate(config, self.successful_runner, self.status_runner)
            self.assertEqual(2, count)
            self.assertEqual(before, self.tree_hash(source))
            self.assertEqual(
                self.status_runner(output.parent, output.name).stdout,
                (output / "run" / "results.json").read_text(encoding="utf-8"),
            )
            self.assertEqual(
                {"assert-evaluation.yaml", "taxonomy.json", "run"},
                {p.name for p in output.iterdir()},
            )
            native = yaml.safe_load((output / "assert-evaluation.yaml").read_text())
            self.assertEqual((source / "evaluations").resolve(), output.parent)
            self.assertEqual(output.name, native["suite"])
            self.assertEqual(str((source / "test_set.jsonl").resolve()), native["pipeline"]["inference"]["test_set_path"])
            self.assertEqual(str((source / "taxonomy.json").resolve()), native["pipeline"]["judge"]["taxonomy_path"])
            self.assertEqual("Answer accurately.", native["pipeline"]["inference"]["target"]["system_prompt"])
            self.assertEqual((source / "taxonomy.json").read_bytes(), (output / "taxonomy.json").read_bytes())

    def test_evaluation_streams_and_native_status_captures_json(self) -> None:
        with mock.patch("run_support._assert_executable", return_value=Path("assert-ai")), \
             mock.patch.object(evaluate_model, "_assert_executable", return_value=Path("assert-ai")), \
             mock.patch.object(evaluate_model.subprocess, "run") as run:
            evaluate_model.run_assert(Path("evaluation.yaml"))
            execution = run.call_args
            evaluate_model.run_assert_status(Path("outputs"), "candidate")
            status = run.call_args
        self.assertNotIn("capture_output", execution.kwargs)
        self.assertTrue(status.kwargs["capture_output"])
        self.assertEqual(["results", "status", "candidate", "run"], status.args[0][1:5])

    def test_existing_output_is_not_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            config, source = self.create_inputs(Path(temp))
            destination = source / "evaluations" / "eval-01_candidate"
            destination.mkdir(parents=True)
            runner = mock.Mock()
            with mock.patch.object(evaluate_model, "numbered_output_path", return_value=destination), \
                 self.assertRaisesRegex(evaluate_model.EvaluationError, "already exists"):
                evaluate_model.evaluate(config, runner, self.status_runner)
            runner.assert_not_called()
            self.assertEqual([], list(destination.iterdir()))

    def test_failed_or_incomplete_runs_never_get_an_export(self) -> None:
        for scenario in ("provider", "status-command", "incomplete", "duplicate", "missing", "invalid-json"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                config, source = self.create_inputs(root)

                def status_runner(results_dir: Path, suite: str) -> subprocess.CompletedProcess[str]:
                    result = self.status_runner(results_dir, suite)
                    if scenario == "status-command":
                        return subprocess.CompletedProcess([], 2, stderr="status diagnostics")
                    if scenario == "invalid-json":
                        result.stdout = "not json"
                        return result
                    payload = json.loads(result.stdout)
                    if scenario == "incomplete":
                        payload["status"] = "failed"
                    elif scenario == "duplicate":
                        payload["prompt_rows"][1] = payload["prompt_rows"][0]
                    elif scenario == "missing":
                        payload["prompt_metrics"]["scored_total"] = 1
                    result.stdout = json.dumps(payload)
                    return result

                runner = self.successful_runner if scenario != "provider" else (
                    lambda _: subprocess.CompletedProcess([], 2, stderr="provider diagnostics")
                )
                with self.assertRaises(evaluate_model.EvaluationError):
                    evaluate_model.evaluate(config, runner, status_runner)
                output = source / "evaluations" / "eval-01_candidate"
                self.assertTrue((output / "assert-evaluation.yaml").is_file())
                self.assertFalse((output / "run" / "results.json").exists())
                self.assertEqual(
                    {"assert-evaluation.yaml", "taxonomy.json", "run"} if scenario != "provider"
                    else {"assert-evaluation.yaml", "taxonomy.json"},
                    {p.name for p in output.iterdir()},
                )

    def test_partial_generation_is_rejected_before_provider_calls(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            config, source = self.create_inputs(Path(temp))
            path = source / "test_set.jsonl"
            path.write_text(path.read_text().splitlines()[0] + "\n", encoding="utf-8")
            runner = mock.Mock()
            with self.assertRaisesRegex(evaluate_model.EvaluationError, "1/2 complete"):
                evaluate_model.evaluate(config, runner, self.status_runner)
            runner.assert_not_called()

    def test_incompatible_prompts_are_rejected_before_provider_calls(self) -> None:
        for seed in (
            {"description": " \n\t"},
            {"description": "Request", "system_prompt": "Per-case instructions"},
        ):
            with self.subTest(seed=seed), tempfile.TemporaryDirectory() as temp:
                config, source = self.create_inputs(Path(temp))
                path = source / "test_set.jsonl"
                rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
                rows[0]["seed"] = seed
                content = "".join(json.dumps(row) + "\n" for row in rows)
                path.write_text(content, encoding="utf-8")
                runner = mock.Mock()
                status_runner = mock.Mock()
                with self.assertRaises(evaluate_model.EvaluationError):
                    evaluate_model.evaluate(config, runner, status_runner)
                runner.assert_not_called()
                status_runner.assert_not_called()
                self.assertFalse((source / "evaluations").exists())
                self.assertEqual(content, path.read_text(encoding="utf-8"))

    def test_cli_overrides_keep_source_and_use_numbered_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config, source = self.create_inputs(root)
            raw = json.loads(config.read_text())
            raw["test_set_folder"] = "${MISSING_TEST_SELECTION}"
            config.write_text(json.dumps(raw), encoding="utf-8")
            before = self.tree_hash(source)
            first, _ = evaluate_model.evaluate(
                config, self.successful_runner, self.status_runner,
                test_set_folder=source, output_name="evaluation",
            )
            first_hash = self.tree_hash(first)
            second, _ = evaluate_model.evaluate(
                config, self.successful_runner, self.status_runner,
                test_set_folder=source, output_name="evaluation",
            )
            with mock.patch.object(evaluate_model, "numbered_output_path", return_value=first):
                with self.assertRaisesRegex(evaluate_model.EvaluationError, "already exists"):
                    evaluate_model.evaluate(
                        config, self.successful_runner, self.status_runner,
                        test_set_folder=source, output_name="evaluation",
                    )
            self.assertEqual("eval-01_evaluation", first.name)
            self.assertEqual("eval-02_evaluation", second.name)
            self.assertEqual((source / "evaluations").resolve(), first.parent)
            self.assertEqual(first.parent, second.parent)
            self.assertEqual(before, self.tree_hash(source))
            self.assertEqual(first_hash, self.tree_hash(first))

    def test_evaluation_traces_back_to_test_set_and_original_taxonomy(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            config, source = self.create_inputs(Path(temp))
            output, _ = evaluate_model.evaluate(config, self.successful_runner, self.status_runner)
            native = yaml.safe_load((output / "run" / "config.yaml").read_text())
            test_set = Path(native["pipeline"]["inference"]["test_set_path"]).parent
            generation = yaml.safe_load((test_set / "assert-generation.yaml").read_text())
            taxonomy = Path(generation["pipeline"]["test_set"]["taxonomy_path"])
            self.assertEqual(source.resolve(), test_set)
            self.assertEqual(test_set, output.parent.parent)
            self.assertEqual(taxonomy.parent, test_set.parent.parent)
            self.assertTrue(taxonomy.is_file())

    def test_output_paths_cannot_place_evaluation_under_an_unrelated_taxonomy(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            config, _ = self.create_inputs(Path(temp))
            for name in ("..", "..\\outside", "C:\\outside", "other/run"):
                with self.subTest(name=name):
                    runner = mock.Mock()
                    with self.assertRaisesRegex(evaluate_model.EvaluationError, "output_name"):
                        evaluate_model.evaluate(config, runner, self.status_runner, output_name=name)
                    runner.assert_not_called()

    def test_credentials_and_missing_deployments_are_reported(self) -> None:
        for model in ({"token": "do-not-save"}, {"name": "azure/${EVALGATE_MISSING_DEPLOYMENT}"}):
            with self.subTest(model=model), tempfile.TemporaryDirectory() as temp:
                config, _ = self.create_inputs(Path(temp))
                raw = json.loads(config.read_text())
                raw["candidate"]["model"] = model
                config.write_text(json.dumps(raw), encoding="utf-8")
                with mock.patch.dict("os.environ", {}, clear=True):
                    with self.assertRaises(evaluate_model.EvaluationError):
                        evaluate_model.load_evaluation_config(config)

    def test_rejects_settings_for_multi_turn_or_tool_targets_before_calls(self) -> None:
        for key in ("max_turns", "max_tool_calls", "tool_timeout_s", "startup_timeout_s"):
            with self.subTest(key=key), tempfile.TemporaryDirectory() as temp:
                config, _ = self.create_inputs(Path(temp))
                raw = json.loads(config.read_text())
                raw["inference"] = {key: 1}
                config.write_text(json.dumps(raw), encoding="utf-8")
                runner = mock.Mock()
                with self.assertRaisesRegex(evaluate_model.EvaluationError, "Unsupported inference"):
                    evaluate_model.evaluate(config, runner, self.status_runner)
                runner.assert_not_called()


if __name__ == "__main__":
    unittest.main()
