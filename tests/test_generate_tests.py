import importlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import yaml

import run_support

generate_tests = importlib.import_module("2_generate_tests")
systematize = importlib.import_module("1_systematize")


class GenerateTestsTests(unittest.TestCase):
    def config(self, root: Path, output_name: str = "output") -> Path:
        source = root / "reviewed"
        source.mkdir(exist_ok=True)
        (source / "assert-systematize.yaml").write_text(yaml.safe_dump({
            "behavior": {"name": "support_scope", "description": "Test support requests."},
        }), encoding="utf-8")
        (source / "taxonomy.json").write_text('{"reviewed": true}\n', encoding="utf-8")
        (root / "context.txt").write_text("A support assistant.", encoding="utf-8")
        config = {
            "systematization_folder": "reviewed",
            "context_file": "context.txt",
            "output_name": output_name,
            "pipeline": {
                "test_set": {
                    "prompt": {
                        "sample_size": 10,
                        "model": {"name": "openai/generation", "max_tokens": 1000},
                    }
                },
                "judge": {
                    "model": {"name": "openai/judge", "max_tokens": 1000},
                    "n": 1,
                },
            },
        }
        path = root / "config.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        return path

    @staticmethod
    def success_runner(config_path: Path) -> subprocess.CompletedProcess[str]:
        native = config_path.parent
        rows = [
            {
                "type": "prompt",
                "test_case_id": f"test_case_{index:06d}",
                "seed": {"description": f"Request {index}", "system_prompt": ""},
            }
            for index in range(1, 11)
        ]
        (native / "test_set.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess([], 0)

    def test_generates_complete_saved_set_from_config_relative_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "configs"
            root.mkdir()
            config_path = self.config(root)
            config = json.loads(config_path.read_text())
            del config["output_name"]
            config_path.write_text(json.dumps(config), encoding="utf-8")

            output, count = generate_tests.generate(config_path, self.success_runner)

            self.assertEqual(10, count)
            self.assertEqual("set-01", output.name)
            native = yaml.safe_load((output / "assert-generation.yaml").read_text())
            self.assertEqual("Test support requests.", native["behavior"]["description"])
            self.assertEqual("A support assistant.", native["context"])
            self.assertFalse(native["pipeline"]["judge"]["enabled"])
            self.assertNotIn("systematize", native["pipeline"])
            self.assertEqual(str((root / "reviewed" / "taxonomy.json").resolve()), native["pipeline"]["test_set"]["taxonomy_path"])
            self.assertEqual((root / "reviewed" / "test-sets").resolve(), output.parent)
            self.assertEqual(
                (root / "reviewed" / "taxonomy.json").read_bytes(),
                (output / "taxonomy.json").read_bytes(),
            )
            self.assertEqual(output.name, native["suite"])
            self.assertEqual(str(output.parent), native["artifacts_root"])
            self.assertEqual(
                {"assert-generation.yaml", "test_set.jsonl", "taxonomy.json"},
                {p.name for p in output.iterdir()},
            )

    def test_native_generation_does_not_capture_progress(self) -> None:
        with mock.patch.object(run_support, "_assert_executable", return_value=Path("assert-ai")), \
             mock.patch.object(generate_tests.subprocess, "run") as run:
            generate_tests.run_assert(Path("generation.yaml"))

        self.assertNotIn("capture_output", run.call_args.kwargs)
        self.assertNotIn("stdout", run.call_args.kwargs)
        self.assertNotIn("stderr", run.call_args.kwargs)

    def test_generation_accepts_inline_context(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = self.config(Path(temp))
            config = json.loads(path.read_text())
            del config["context_file"]
            config["context"] = "A different application."
            path.write_text(json.dumps(config), encoding="utf-8")
            output, _ = generate_tests.generate(path, self.success_runner)
            native = yaml.safe_load((output / "assert-generation.yaml").read_text())
            self.assertEqual("A different application.", native["context"])

    def test_invalid_generation_context_rejected_before_calls(self) -> None:
        for scenario in ("missing", "blank", "missing-file", "conflict"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path = self.config(root)
                config = json.loads(path.read_text())
                if scenario == "missing":
                    del config["context_file"]
                elif scenario == "blank":
                    (root / "context.txt").write_text(" \n", encoding="utf-8")
                elif scenario == "missing-file":
                    (root / "context.txt").unlink()
                else:
                    config["context"] = "Conflicting context."
                path.write_text(json.dumps(config), encoding="utf-8")
                runner = mock.Mock()
                with self.assertRaisesRegex(generate_tests.GenerationError, "context"):
                    generate_tests.generate(path, runner)
                runner.assert_not_called()
                self.assertFalse((root / "reviewed" / "test-sets").exists())

    def test_stale_output_selection_is_not_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_path = self.config(root)
            existing = root / "reviewed" / "test-sets" / "set-01_output"
            existing.mkdir(parents=True)
            runner = mock.Mock()

            with mock.patch.object(generate_tests, "numbered_output_path", return_value=existing), \
                 self.assertRaises(generate_tests.GenerationError):
                generate_tests.generate(config_path, runner)

            runner.assert_not_called()
            self.assertTrue(existing.is_dir())

    def test_rejects_short_output_even_when_child_succeeds(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_path = self.config(root)

            def short_runner(config_path: Path) -> subprocess.CompletedProcess[str]:
                native = config_path.parent
                (native / "test_set.jsonl").write_text(
                    json.dumps(
                        {
                            "type": "prompt",
                            "test_case_id": "test_case_000001",
                            "seed": {"description": "One request"},
                        }
                    )
                    + "\n",
                    encoding="utf-8",
                )
                return subprocess.CompletedProcess([], 0)

            with self.assertRaisesRegex(
                generate_tests.GenerationError, r"1/10 complete"
            ):
                generate_tests.generate(config_path, short_runner)

            output = root / "reviewed" / "test-sets" / "set-01_output"
            self.assertTrue((output / "test_set.jsonl").is_file())
            self.assertEqual(
                {"assert-generation.yaml", "taxonomy.json", "test_set.jsonl"},
                {p.name for p in output.iterdir()},
            )

    def test_rejects_incompatible_generated_prompts_without_rewriting_them(self) -> None:
        for seed, message in (
            ({"description": ""}, "non-empty request description"),
            ({"description": " \n\t"}, "non-empty request description"),
            ({"description": "Request", "system_prompt": "Per-case instructions"}, "seed.system_prompt"),
        ):
            with self.subTest(seed=seed), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                config_path = self.config(root)
                content = "".join(
                    json.dumps({"type": "prompt", "test_case_id": f"case-{i}", "seed": seed}) + "\n"
                    for i in range(10)
                )

                def runner(native_path: Path) -> subprocess.CompletedProcess[str]:
                    (native_path.parent / "test_set.jsonl").write_text(content, encoding="utf-8")
                    return subprocess.CompletedProcess([], 0)

                with self.assertRaisesRegex(generate_tests.GenerationError, message):
                    generate_tests.generate(config_path, runner)
                saved = root / "reviewed" / "test-sets" / "set-01_output" / "test_set.jsonl"
                self.assertEqual(content, saved.read_text(encoding="utf-8"))

    def test_child_failure_retains_native_config_and_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_path = self.config(root)
            failure = subprocess.CompletedProcess(
                [], 2, stdout="", stderr="provider detail"
            )

            with self.assertRaisesRegex(
                generate_tests.GenerationError, "exit code 2"
            ) as error:
                generate_tests.generate(config_path, lambda _: failure)

            output = root / "reviewed" / "test-sets" / "set-01_output"
            self.assertIn("provider detail", str(error.exception))
            self.assertEqual(
                {"assert-generation.yaml", "taxonomy.json"},
                {p.name for p in output.iterdir()},
            )

    def test_rejects_credential_fields_in_config(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_path = self.config(root)
            config = json.loads(config_path.read_text())
            config["AZURE_API_KEY"] = "do-not-save"
            config_path.write_text(json.dumps(config), encoding="utf-8")

            with self.assertRaisesRegex(
                generate_tests.GenerationError, "Credentials are not allowed"
            ):
                generate_tests.load_generation_config(config_path)

    def test_resolves_model_environment_variables(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_path = self.config(root)
            config = json.loads(config_path.read_text())
            config["pipeline"]["test_set"]["prompt"]["model"]["name"] = (
                "azure/gpt5_series/${EVALGATE_AZURE_DEPLOYMENT}"
            )
            config_path.write_text(json.dumps(config), encoding="utf-8")

            with mock.patch.dict(
                "os.environ", {"EVALGATE_AZURE_DEPLOYMENT": "demo-deployment"}
            ):
                resolved, _, _ = generate_tests.load_generation_config(config_path)

            self.assertEqual(
                "azure/gpt5_series/demo-deployment",
                resolved["pipeline"]["test_set"]["prompt"]["model"]["name"],
            )

    def test_different_taxonomies_have_separate_test_set_lineages(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_path = self.config(root, "tests")
            other = root / "other-taxonomy"
            other.mkdir()
            for name in ("assert-systematize.yaml", "taxonomy.json"):
                (other / name).write_bytes((root / "reviewed" / name).read_bytes())
            first, _ = generate_tests.generate(config_path, self.success_runner)
            second, _ = generate_tests.generate(config_path, self.success_runner, systematization_folder=other)
            self.assertEqual((root / "reviewed" / "test-sets").resolve(), first.parent)
            self.assertEqual((other / "test-sets").resolve(), second.parent)
            self.assertEqual(first.name, second.name)

    def test_rejects_output_paths_that_could_break_lineage(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_path = self.config(root)
            for name in ("..", "..\\outside", "C:\\outside", "other/tests", ""):
                with self.subTest(name=name):
                    runner = mock.Mock()
                    with self.assertRaisesRegex(generate_tests.GenerationError, "output_name"):
                        generate_tests.generate(config_path, runner, output_name=name)
                    runner.assert_not_called()

    def test_custom_outputs_are_unique_and_collision_preserves_previous_run(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_path = self.config(root, "first")
            first, _ = generate_tests.generate(config_path, self.success_runner)
            before = (first / "test_set.jsonl").read_bytes()
            second, _ = generate_tests.generate(config_path, self.success_runner, output_name="second")
            runner = mock.Mock()
            with mock.patch.object(generate_tests, "numbered_output_path", return_value=first):
                with self.assertRaisesRegex(generate_tests.GenerationError, "already exists"):
                    generate_tests.generate(config_path, runner)

            self.assertEqual("set-01_first", first.name)
            self.assertEqual("set-02_second", second.name)
            self.assertEqual((root / "reviewed" / "test-sets").resolve(), first.parent)
            self.assertEqual(before, (first / "test_set.jsonl").read_bytes())
            runner.assert_not_called()

    def test_explicit_handoff_overrides_placeholder_and_retains_source(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = self.config(root)
            raw = json.loads(path.read_text())
            raw["systematization_folder"] = "${MISSING_SELECTION}"
            path.write_text(json.dumps(raw), encoding="utf-8")
            source = root / "reviewed"
            before = {p.name: p.read_bytes() for p in source.iterdir()}
            output, _ = generate_tests.generate(
                path, self.success_runner, systematization_folder=source,
                output_name="selected-tests",
            )
            self.assertEqual("set-01_selected-tests", output.name)
            self.assertEqual((source / "test-sets").resolve(), output.parent)
            self.assertEqual(before, {p.name: p.read_bytes() for p in source.iterdir() if p.is_file()})

    def test_missing_taxonomy_and_combined_pipeline_rejected_before_calls(self) -> None:
        for scenario in ("missing", "combined"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path = self.config(root)
                if scenario == "missing":
                    (root / "reviewed" / "taxonomy.json").unlink()
                else:
                    raw = json.loads(path.read_text())
                    raw["pipeline"]["systematize"] = {}
                    path.write_text(json.dumps(raw), encoding="utf-8")
                runner = mock.Mock()
                with self.assertRaises(generate_tests.GenerationError):
                    generate_tests.generate(path, runner)
                runner.assert_not_called()
                self.assertFalse((root / "reviewed" / "test-sets").exists())


class SystematizeTests(unittest.TestCase):
    def test_systematizes_only_and_saves_resolved_text_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "behavior.txt").write_text("Support policy.", encoding="utf-8")
            path = root / "systematize.json"
            path.write_text(json.dumps({
                "behavior": {"name": "support"},
                "behavior_file": "behavior.txt",
                "output_folder": "outputs/support",
                "pipeline": {"systematize": {
                    "model": {"name": "openai/research"}, "web_search": False,
                }},
            }), encoding="utf-8")

            def runner(native_path: Path) -> subprocess.CompletedProcess[str]:
                native = yaml.safe_load(native_path.read_text())
                self.assertEqual({"systematize"}, set(native["pipeline"]))
                self.assertEqual("Support policy.", native["behavior"]["description"])
                self.assertNotIn("context", native)
                for name in ("systematization.json", "taxonomy.json"):
                    (native_path.parent / name).write_text("{}", encoding="utf-8")
                return subprocess.CompletedProcess([], 0)

            output = systematize.systematize(path, runner)
            self.assertEqual((root / "outputs" / "support" / "taxonomy-01").resolve(), output)
            self.assertEqual(
                {"assert-systematize.yaml", "systematization.json", "taxonomy.json"},
                {p.name for p in output.iterdir()},
            )
            before = (output / "assert-systematize.yaml").read_bytes()
            second = systematize.systematize(path, runner)
            self.assertEqual("taxonomy-02", second.name)
            self.assertEqual(output.parent, second.parent)
            self.assertEqual(before, (output / "assert-systematize.yaml").read_bytes())

    def test_failure_or_missing_output_does_not_succeed(self) -> None:
        for scenario in ("provider", "missing-taxonomy"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path = root / "config.json"
                path.write_text(json.dumps({
                    "behavior": {"name": "support", "description": "Support policy."},
                    "output_folder": "outputs/support",
                    "pipeline": {"systematize": {"model": {"name": "openai/research"}}},
                }), encoding="utf-8")

                def runner(native_path: Path) -> subprocess.CompletedProcess[str]:
                    (native_path.parent / "systematization.json").write_text("{}", encoding="utf-8")
                    return subprocess.CompletedProcess([], 2 if scenario == "provider" else 0, stderr="provider detail")

                with self.assertRaisesRegex(run_support.RunError, "exit code 2|Missing taxonomy"):
                    systematize.systematize(path, runner)
                self.assertTrue((root / "outputs" / "support" / "taxonomy-01" / "assert-systematize.yaml").is_file())

    def test_systematization_rejects_context(self) -> None:
        for key in ("context", "context_file"):
            with self.subTest(key=key), tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / "config.json"
                path.write_text(json.dumps({
                    "behavior": {"name": "support", "description": "Support policy."},
                    key: "Application context",
                    "output_folder": "outputs/support",
                    "pipeline": {"systematize": {"model": {"name": "openai/research"}}},
                }), encoding="utf-8")
                runner = mock.Mock()
                with self.assertRaisesRegex(run_support.RunError, f"Unsupported config field.*{key}"):
                    systematize.systematize(path, runner)
                runner.assert_not_called()


class NumberedOutputTests(unittest.TestCase):
    def test_numbers_follow_highest_existing_sibling_without_reusing_gaps(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            parent = Path(temp) / "evaluations"
            self.assertEqual("eval-01", run_support.numbered_output_path(parent, "eval").name)
            self.assertFalse(parent.exists())
            parent.mkdir()
            for name in ("eval-01_first", "eval-03_second", "set-99", "eval-50junk"):
                (parent / name).mkdir()
            (parent / "eval-04_reserved").write_text("Keep this file.", encoding="utf-8")

            self.assertEqual("eval-05_third", run_support.numbered_output_path(parent, "eval", "third").name)
            self.assertEqual("eval-01", run_support.numbered_output_path(parent / "other", "eval").name)
            (parent / "eval-99_final").mkdir()
            self.assertEqual("eval-100", run_support.numbered_output_path(parent, "eval").name)


if __name__ == "__main__":
    unittest.main()
