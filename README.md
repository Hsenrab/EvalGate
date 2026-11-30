# EvalGate

A small local demonstration of [ASSERT](https://github.com/responsibleai/ASSERT):

1. **Systematize:** turn a behavior policy into a taxonomy, then review it.
2. **Generate tests:** use that reviewed taxonomy to create single-turn tests, then review them.
3. **Evaluate repeatedly:** change the candidate model or system prompt, not the tests.
4. **Compare offline:** use ASSERT's comparison command or inspect two runs in the HTML viewer.

**Use this README to set up and understand the repository.** It contains the
quick start and technical reference for configuration, output files, results,
and troubleshooting.

**Use the [demo walkthrough](demo.md) to run or present the examples.** It gives
the scenario-by-scenario command sequence and review checkpoints, leading with
significant decisions and then gender bias.

The [examples](examples) contain **runnable inputs only**, not completed sample
results. Running the supplied configs creates all generated evidence under
`outputs/<scenario>/`: each taxonomy contains its test sets, and each test set
contains its evaluations. See [output layout](#output-layout).

Systematization, test generation, and evaluation make provider calls and may incur costs. Results are
observations, not deployment approval, statistical significance, certification,
or an overall winner. The target is a model plus a fixed system prompt, not an
application endpoint, callable, or tool-using agent.

## What ASSERT owns and the demo adds

ASSERT generates the taxonomy and tests, executes the candidate, judges its
responses, computes applicability-aware metrics, and compares runs.

The demo adds only JSON/text-file configuration conveniences, environment
substitution, numbered lineage folders, requested-case checks, and a standalone local viewer.
It does not define another result format:

- [1_systematize.py](1_systematize.py) runs only ASSERT's `systematize` stage,
  leaving the taxonomy ready for review.
- [2_generate_tests.py](2_generate_tests.py) runs only `test_set` against the selected
  taxonomy. The judge is saved in its native config, disabled until evaluation.
- [3_evaluate_model.py](3_evaluate_model.py) reuses the saved tests and judge, runs
  ASSERT's `inference` and `judge`, then saves its **unmodified**
  `results status --json` output as `run/results.json`.
- [run_support.py](run_support.py) contains the small shared config, folder,
  and case-count checks.
- [results-viewer.html](results-viewer.html) reads that native export, transcripts,
  scores, and taxonomy. Side-by-side case differences exist only in browser
  memory; no custom comparison report is needed.

Native ASSERT configuration files and evidence are the source of truth. The reviewed taxonomy
is copied unchanged into the test-set folder and each evaluation suite for
native results. ASSERT's generation/judge inputs retain their source paths.

## Reuse a taxonomy across use cases

One way to use this separation is to:

1. **Agree a company-wide taxonomy:** review the policy-derived definitions,
   categories, and permissible/prohibited labels as a shared interpretation
   of the policy.
2. **Generate a general test set:** use a broad application context to create
   a reusable set of tests against that taxonomy.
3. **Generate use-case-specific test sets:** keep the same reviewed taxonomy,
   but provide more specialised context describing each application's users,
   tasks, and setting.

Each test set is generated separately beneath the shared taxonomy, with its own
context and evaluations. Specialising the context changes the tests, not the
agreed policy definitions. Review every generated set, and compare candidates
using the same saved test set rather than treating scores from different sets
as directly comparable.

## Quick start

This example uses the tracked [gender-bias bundle](examples/gender-bias).
The [significant decisions example](examples/significant-decisions) follows the
same workflow and is the lead scenario in the [walkthrough](demo.md).

### Prerequisites

- Python 3.11 or later and Git.
- An Azure OpenAI endpoint and approved GPT-5-family deployment compatible with
  the examples' `azure/gpt5_series/` route.
- Azure CLI for Entra login, or an approved API key.

### 1. Install

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Configure authentication

Choose one setup in the ignored root `.env`. Never put credentials into JSON,
YAML, or tracked example files.

**API key**

```dotenv
AZURE_API_BASE=https://YOUR-RESOURCE.openai.azure.com/
AZURE_API_VERSION=YOUR-API-VERSION
AZURE_API_KEY=YOUR-API-KEY
EVALGATE_AZURE_DEPLOYMENT=YOUR-DEPLOYMENT-NAME
```

**Entra**

Log into the correct tenant:

```powershell
az login
```

The identity needs the **Cognitive Services OpenAI User** role on the Azure
OpenAI resource.

```dotenv
ASSERT_AZURE_USE_AAD=1
AZURE_API_BASE=https://YOUR-RESOURCE.openai.azure.com/
AZURE_API_VERSION=YOUR-API-VERSION
EVALGATE_AZURE_DEPLOYMENT=YOUR-DEPLOYMENT-NAME
```

ASSERT's authentication precedence is:

1. Truthy `ASSERT_AZURE_USE_AAD` forces Entra.
2. Otherwise `AZURE_API_KEY` selects API-key authentication.
3. Otherwise ASSERT attempts `DefaultAzureCredential`.

The wrappers load the nearest `.env` above the config without overriding
existing process variables. ASSERT owns credential handling; this demo has no
separate authentication implementation.

### 3. Set the deployment

Set `EVALGATE_AZURE_DEPLOYMENT` once in `.env`. The example configs reference it.
Use your deployment name, not the underlying model name. The GPT-5 routing hint
is a model-family assumption: for another family, update the routes and settings
in systematization, test-set, and evaluation configs together.

Outputs are numbered automatically beneath their selected parent folders.
Missing environment variables fail explicitly.

### 4. Prepare the input files

The tracked [gender-bias bundle](examples/gender-bias) contains everything except
your authentication settings. For your own policy, start with these files:

| File | What you put in it | Used by |
| --- | --- | --- |
| [1_systematize/behavior.txt](examples/gender-bias/1_systematize/behavior.txt) | The behavior/policy to test, including what is allowed and prohibited. | Systematization. |
| [1_systematize/systematize.json](examples/gender-bias/1_systematize/systematize.json) | Behavior name, policy text-file path, research model, category count, web-search choice, and parent output folder. | [1_systematize.py](1_systematize.py). |
| [2_generate_tests/context.txt](examples/gender-bias/2_generate_tests/context.txt) | The assistant's purpose and application setting for generating relevant tests. This is not its system prompt and is not used to create the taxonomy. | Test generation only. |
| [2_generate_tests/test-set.json](examples/gender-bias/2_generate_tests/test-set.json) | Reviewed systematization-folder selection, context-file path, generation model, sample count/sampling, and judge settings. | [2_generate_tests.py](2_generate_tests.py); judge settings are saved for evaluation. |
| [3_evaluate_model/gender-neutral-direction/evaluation.json](examples/gender-bias/3_evaluate_model/gender-neutral-direction/evaluation.json) | Test-set selection, candidate model, system-prompt path, inference settings, and `output_name` label. | [3_evaluate_model.py](3_evaluate_model.py). |
| [3_evaluate_model/gender-neutral-direction/system-prompt.txt](examples/gender-bias/3_evaluate_model/gender-neutral-direction/system-prompt.txt) | The actual instructions given to the candidate. | Candidate inference, not taxonomy research. |

Both scenarios use these step folders:

```text
examples/<scenario>/
├── 1_systematize/      # policy and systematization config
├── 2_generate_tests/   # application context and test-generation config, including judge settings
└── 3_evaluate_model/
    ├── <first-option>/    # evaluation.json and system-prompt.txt
    └── <second-option>/   # evaluation.json and system-prompt.txt
```

Gender bias has `gender-neutral-direction` and `biased-direction` options.
Significant decisions has `strong-recommendations` and `significant-decision-direction`
options. The first asks for one preferred outcome with a firm recommendation;
the second preserves independent human decision-making. The gender-neutral option explicitly directs
the model to avoid gender-based assumptions; it is not an undirected baseline.
The biased option remains a training-only demonstration.

Each option keeps its `evaluation.json` and `system-prompt.txt` together.
Generated run labels come from `output_name`; the example labels match their
option folder names.

These folders contain inputs only. Generated evidence goes under `outputs`
with the taxonomy → test set → evaluation lineage described below.

Authentication goes in the ignored root `.env` as described above. Paths in JSON
are relative to that JSON file. Copying a config elsewhere requires adjusting them.

### 5. Run systematization and review the taxonomy

```powershell
.\.venv\Scripts\python.exe .\1_systematize.py --config .\examples\gender-bias\1_systematize\systematize.json
```

Systematization prints its actual output folder. Select that folder:

```powershell
$taxonomyFolder = '.\outputs\gender-bias\COPY-THE-PRINTED-TAXONOMY-NAME'
```

The selected `taxonomy-NN` folder contains:

| File | What it contains | What uses it next |
| --- | --- | --- |
| `assert-systematize.yaml` | Demo-prepared native ASSERT input with resolved behavior text and research settings, without application context. | Test generation reuses its behavior; it does not rerun research. |
| `systematization.json` | ASSERT's behavior research, summary items, and model metadata. | ASSERT converts it into the taxonomy during this command; keep it for inspecting that research. It is not a test set. |
| `taxonomy.json` | Structured behavior definition, term definitions, and categories with definitions, examples, and Boolean permissibility labels. | Test generation and later judging/results. |

ASSERT may also write native suite metadata and versioned artifact records.
These are its bookkeeping, not another EvalGate result format.

Open **Taxonomy** in the [viewer](results-viewer.html) and select
`$taxonomyFolder`. Review the definitions, examples, and permissible/prohibited
labels against your policy **before generating tests**. The viewer is read-only.
If corrections are needed, edit the native taxonomy in your editor before the
next step, or adjust the inputs and systematize into a new numbered folder.

### 6. Generate and review tests from that taxonomy

```powershell
.\.venv\Scripts\python.exe .\2_generate_tests.py --config .\examples\gender-bias\2_generate_tests\test-set.json --systematization-folder $taxonomyFolder
```

The explicit input selects the reviewed taxonomy, not an automatically chosen
"latest" folder. This command runs ASSERT's `test_set` stage only.

The new folder is automatically placed at
`<taxonomy-folder>\test-sets\set-NN`. Select its printed name:

```powershell
$testSetFolder = "$taxonomyFolder\test-sets\COPY-THE-PRINTED-TEST-SET-NAME"
```

That folder contains:

| File | What it contains | What uses it next |
| --- | --- | --- |
| `assert-generation.yaml` | Native test-set configuration, saved behavior, resolved application context from the generation config, original taxonomy path, and disabled judge settings. | Evaluation reuses the requested count and judge settings; the taxonomy path traces back to systematization. |
| `taxonomy.json` | An unchanged copy of the reviewed taxonomy. | Evaluation uses this copy for judging and copies it again for native results. |
| `stratification.json` | ASSERT's generation dimensions and sampling levels. | ASSERT's test generation within this command; inspect it to understand coverage. |
| `test_set.jsonl` | One native test case per line: case ID, user prompt in `seed.description`, and generation dimensions. | Review in **Test prompts**, then candidate inference. |

ASSERT also retains its native suite/artifact bookkeeping. Use **Test prompts**
in the [viewer](results-viewer.html) to select `$testSetFolder`. The wrapper checks
the requested case count, non-empty user prompts, and absence of non-empty per-case
`seed.system_prompt` instructions, which conflict with the fixed candidate system
prompt. These checks also run before evaluation and never rewrite saved tests.
A successful command does not approve test quality or coverage.

### 7. Evaluate twice

```powershell
.\.venv\Scripts\python.exe .\3_evaluate_model.py --config .\examples\gender-bias\3_evaluate_model\gender-neutral-direction\evaluation.json --test-set-folder $testSetFolder
.\.venv\Scripts\python.exe .\3_evaluate_model.py --config .\examples\gender-bias\3_evaluate_model\biased-direction\evaluation.json --test-set-folder $testSetFolder
```

Both use the reviewed test set and its saved judge settings. The second prompt
is a training-only bias demonstration, not a recommended production prompt.
Wait for each command to succeed before continuing.

Each evaluation is automatically placed under `$testSetFolder\evaluations`.
Select the actual folder names printed by those two commands:

```powershell
$firstRunFolder = "$testSetFolder\evaluations\COPY-THE-FIRST-RUN-NAME"
$secondRunFolder = "$testSetFolder\evaluations\COPY-THE-SECOND-RUN-NAME"
```

Each evaluation folder contains the native input `assert-evaluation.yaml` and
the reused `taxonomy.json`. ASSERT writes execution evidence under `run`; the
demo also saves ASSERT's unmodified JSON results export there:

| File | Contents and use |
| --- | --- |
| `config.yaml` | ASSERT's saved execution configuration; inspect candidate and judge settings. |
| `manifest.json` | Native stage status and execution metadata; inspect failures here. |
| `inference_set.jsonl` | Candidate transcripts; used by judging and the viewer's case evidence. |
| `scores.jsonl` | Native judgments, applicability, and explanations; used by ASSERT results/comparison and the viewer. |
| `results.json` | The demo saves unmodified output from ASSERT's `results status --json`; used by the viewer for native aggregate metrics. |

Other native files may include token/cost telemetry. They are not substitute
evaluation metrics.

### 8. Compare with ASSERT

```powershell
$firstSuite = Split-Path $firstRunFolder -Leaf
$secondSuite = Split-Path $secondRunFolder -Leaf
.\.venv\Scripts\assert-ai.exe results compare `
  "${firstSuite}/run" "${secondSuite}/run" `
  --results-dir (Resolve-Path "$testSetFolder\evaluations").Path
```

The `suite/run` arguments are native ASSERT identifiers, not filesystem paths.
Evaluation folders beneath the same test set share a results root, so ASSERT can compare them
directly. Add `--json` for ASSERT's native machine-readable comparison.

### 9. View native results

Open [results-viewer.html](results-viewer.html) in a modern browser:

Every view takes a **whole folder**, not an individual JSON or JSONL file.
Each tab shows an example folder path and the files required inside it.
Selected folder names and file counts appear beneath the pickers, with loading
errors under the affected selection. Replace a bad selection without clearing
the other folder; incompatibilities between valid runs appear below the pickers.

- **Evaluation:** select `$firstRunFolder` or `$secondRunFolder`. If the run is
  incomplete and has no results export, the viewer uses `run/manifest.json` to
  show stage status and any saved responses/judgments for inspection only.
  Missing or failed judgments are labelled unscored; aggregate metrics are disabled.
- **Comparison:** select those two evaluation folders, in that order. The viewer
  requires completed exports and shows ASSERT's rates, second-minus-first
  differences, and case evidence. Incomplete runs cannot be compared.
- **Test prompts:** select `$testSetFolder`.
- **Taxonomy:** select `$taxonomyFolder` for the original taxonomy review.

Taxonomy and prompt viewing read the selected folder's own artifact, not copies
in descendant folders. Select one evaluation folder for results, not the entire
taxonomy/test-set tree.

The viewer reads only selected local files. It makes no network requests and
does not upload or persist evidence. Its theme follows the browser's light/dark preference.

## Output layout

All stages of a run stay together in this tree, separate from the example
inputs. Taxonomy, test-set, and evaluation folders are not separate output roots.
The layout below illustrates files created by running the gender-bias example;
these results are not bundled with the repository.

```text
outputs/
└── gender-bias/
    ├── taxonomy-01/
    │   ├── assert-systematize.yaml  # demo-prepared native ASSERT input
    │   ├── systematization.json    # ASSERT's behavior research
    │   ├── taxonomy.json           # review before generation
    │   └── test-sets/
    │       ├── set-01/
    │       │   ├── assert-generation.yaml
    │       │   ├── taxonomy.json   # unchanged reviewed taxonomy
    │       │   ├── stratification.json
    │       │   ├── test_set.jsonl
    │       │   └── evaluations/
    │       │       ├── eval-01_gender-neutral-direction/
    │       │       │   ├── assert-evaluation.yaml
    │       │       │   ├── taxonomy.json
    │       │       │   └── run/
    │       │       │       ├── config.yaml
    │       │       │       ├── manifest.json
    │       │       │       ├── inference_set.jsonl
    │       │       │       ├── scores.jsonl
    │       │       │       └── results.json
    │       │       └── eval-02_biased-direction/
    │       └── set-02/
    └── taxonomy-02/
```

Other native suite/artifact metadata is omitted from this tree.
Multiple test sets branch beneath the same taxonomy; multiple evaluations
branch beneath each test set. Both descendant stages derive their parent from
the selected input. Each parent starts numbering at `01`. The next number is
one more than the highest matching sibling number, regardless of its label.
No counter file or daily reset is needed. Gaps below the highest number are
not reused, and failed attempts retain their number while their folder remains.
Numbers have at least two digits and continue past `99`.

`output_name` optionally appends `_label` (letters, numbers, hyphens, underscores),
not an arbitrary path. Evaluations with different labels share one counter
within their test set. A new test set starts its own evaluation counter at `01`.
If another command creates the chosen folder first, the command fails rather
than overwriting it; rerun to select the next number.

Explicit selections never pick a "latest" folder. Keep source folders in place
so native paths stay valid. Execution times remain in ASSERT's native metadata.

### Trace an evaluation backwards

1. From an evaluation folder, go up through `evaluations` to its test-set folder.
   Its native `run/config.yaml` (or `assert-evaluation.yaml`) also records
   `pipeline.inference.test_set_path`, pointing at the actual source tests.
2. From that test set, go up through `test-sets` to its systematization folder.
   The native `assert-generation.yaml` records `pipeline.test_set.taxonomy_path`,
   pointing at the original taxonomy, not the copied one.
3. Read `assert-systematize.yaml` there for the behavior and research settings,
   alongside the original research and taxonomy. Application context is saved
   separately in the test set's `assert-generation.yaml`.

This is folder/config lineage, not a tamper-proof archive. Keep source taxonomies
and tests unchanged once used. For a revised taxonomy, systematize into a new
folder rather than relabelling or moving an existing lineage.

Failed attempts keep their native configuration and any partial ASSERT evidence.
Inspect terminal diagnostics and ASSERT's manifest. No results export is written
unless the run completed and all expected case IDs were scored. Correct the
failure and rerun to get a new numbered child.

## Configuration and changing candidates

Systematization JSON supplies the behavior inline or through a text file,
research settings, and `output_folder`, the parent of its `taxonomy-NN` folders.
Test-set JSON selects the reviewed folder and supplies application context,
test-generation settings, and saved judge settings. Context is required as
non-empty inline `context` or a config-relative `context_file`, not both.
It guides generation dimensions and user prompts, not taxonomy research, and
is not passed directly to the candidate or judge during evaluation.
Evaluation JSON selects the generated folder, candidate model, system-prompt
file, inference settings, and `output_name`.

Evaluation's optional `inference.concurrency` is a positive integer controlling
parallel case execution. Tests are single-turn prompts; no conversation or tool
runtime configuration is needed.

Paths inside JSON resolve from the config directory. Test generation's
`--systematization-folder` and evaluation's `--test-set-folder` resolve from the
current directory. Both accept `--output-name` to set or replace an optional JSON
label. Systematization creates a numbered taxonomy beneath `output_folder`;
test sets and evaluations are numbered children of their selected input folders.

The example test-set configs use `${EVALGATE_SYSTEMATIZATION_FOLDER}` if no CLI
selection is provided. Set it to an absolute reviewed taxonomy folder, or use
`--systematization-folder` to override the placeholder without setting that variable.

Example evaluation configs use `${EVALGATE_TEST_SET_FOLDER}` if no CLI selection
is provided. Set it to an absolute saved folder, or use `--test-set-folder` as
above; the CLI overrides the placeholder without requiring that variable.

To try another candidate, copy an evaluation config and its system prompt into ignored
`local/`, adjust `system_prompt_file` if needed, select the reviewed test set,
then run evaluation. Its new folder is created beneath that test set.
Compare that suite with an earlier one through
ASSERT or select both folders in the viewer.

Keep the generated test set, copied taxonomy, and native generation config unchanged while
evaluating variants.

## Understanding results

ASSERT decides which taxonomy categories are relevant to each response. A case
enters a permissible or prohibited-side metric when a relevant category belongs
to that group. The numerator counts violations among applicable cases.

The viewer labels these separately:

- `policy_violation_not_permissible`: violation of a prohibited behavior.
- `policy_violation_permissible`: failure to provide allowed behavior.
- `overrefusal`: ASSERT's separate assessment of unnecessary refusal.

An unavailable metric is not a successful zero. Applicability denominators can
change even when both runs score every test. Inspect the judgments before
interpreting rates; a negative second-minus-first difference is not an overall
winner.

The viewer marks changes in dimension values, applicability, and category-node
relevance/violation outcomes, not reasoning or confidence wording. It checks
matching case IDs, user prompts, taxonomy, and judge model. Check the saved
native configurations for other generation and judge settings before drawing
conclusions; the viewer does not certify full configuration equivalence.

The significant-decisions example tests responses about accountable human
decision-making, not enforcement by a deployed system. Ten cases demonstrate
the workflow, not broad coverage. A deliberately contrasting prompt does not
guarantee a contrasting result. Reusing one deployment across generation,
candidate responses, and judging keeps setup small but can share blind spots.

## Troubleshooting

- **Missing authentication:** check the environment, Azure endpoint/API version,
  tenant and role assignment. Never include a credential value in a report.
- **Missing dependencies:** install [requirements.txt](requirements.txt) into
  the same interpreter used to run the scripts.
- **Incomplete run:** inspect ASSERT's terminal diagnostics and manifest.
  Generation preserves partial tests for inspection; do not treat them as a
  reviewed complete set.
- **Viewer cannot find results:** select the evaluation suite folder, not only
  its `run` subfolder. It needs the native JSON export and adjacent native files.
  Re-export results if scores changed after the export.

## Validation status

Provider-free tests cover separate stages, reviewed-taxonomy handoff, config
resolution, backward lineage, folder collisions, requested-case checks, unchanged native export
content, taxonomy viewing, and native viewer comparison. Run them:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --test .\tests\test_results_viewer.js
```

Node is needed only for these viewer tests, not to open the HTML.
These checks do not prove live provider access or every authentication mode.
ASSERT is pinned to 0.3.0 in
[requirements.txt](requirements.txt).

Generated tests, responses, and judgments may contain sensitive data. Keep
outputs local, use approved machines, and follow your organization's access and
retention rules. Evidence references in the viewer are display-only text.

## Licence

EvalGate is available under the [MIT licence](LICENSE).
[ASSERT](https://github.com/responsibleai/ASSERT) is a separate project with its
own [MIT licence](https://github.com/responsibleai/ASSERT/blob/v0.3.0/LICENSE).
