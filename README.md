# EvalGate

EvalGate is a lightweight, local workflow for evaluating AI assistants against
behavior-specific tests. It wraps a pinned
[ASSERT](https://github.com/responsibleai/ASSERT) release so you can:

1. **Generate once** — create and review a reusable single-turn test set.
2. **Evaluate repeatedly** — run model, system-prompt, or model-setting
   variants against the same saved cases and judge settings.
3. **Compare offline** — inspect metric differences and changed case evidence
   without making additional model calls.

EvalGate reports observed evidence. It does not assign deployment approval,
statistical significance, safety certification, or an overall winner.
Generation and evaluation make provider calls and may incur usage costs.

The supported demo target is a single-turn model plus a system prompt, not a
callable, an application endpoint, or a tool-using agent. For those broader
evaluation workflows, see [ASSERT](https://github.com/responsibleai/ASSERT).

For presentations, the [walkthrough](demo.md) leads with significant decisions
(helpful-only versus policy-aligned instructions), followed by a shorter
gender-bias example. Either example runs independently after shared setup;
neither guarantees a particular contrast or deployed policy enforcement.

## What ASSERT owns and EvalGate adds

ASSERT turns behavior requirements and application context into a structured
taxonomy and generated tests, executes those tests against a target, and uses
an LLM judge to produce scored evidence. EvalGate invokes that pipeline rather
than implementing its own generator, judge, or metric definitions.

| Area | ASSERT | EvalGate |
| --- | --- | --- |
| Taxonomy and tests | Systematization and test generation | File/config conveniences, requested-count checks, and a human-review workflow |
| Execution and judging | Candidate execution and LLM judgment | Separate generation/evaluation commands, saved-input copies and integrity checks |
| Authentication | Provider integration and Azure credential handling | Environment-based configuration; no separate authentication implementation |
| Metrics | Applicability rules, counts, and rates | Compact summaries and validation of metric consistency |
| Comparison | Native aggregate and category-level comparison | Compatibility-checked, self-contained per-case evidence with second-minus-first differences |
| Viewing | Native local viewer using Node.js tooling | Standalone local HTML viewer requiring no Node.js setup |

This repository exists as a compact, Azure-oriented teaching workflow with
reviewable steps and a no-Node viewer, not because generation, evaluation,
comparison, or viewing are unique to EvalGate. Use ASSERT directly when its
broader workflow better fits your target.

## Quick start

This path uses the tracked, non-sensitive
[gender-bias end-to-end demo](examples/end-to-end). This is the canonical
gender-bias bundle: generation inputs and both evaluation candidates live
together. The older `examples/gender-bias/` bundle has been removed; generate
and review a test set with this workflow rather than using its standalone
taxonomy and prompts as a completed run.

For commands covering both gender bias and significant decisions, see the
[demo walkthrough](demo.md).

### Prerequisites

- Python 3.11 or later
- Git
- An Azure OpenAI endpoint and an approved GPT-5-family deployment compatible
  with the examples' `azure/gpt5_series/` route
- Azure CLI for Entra login, or an approved API key

### 1. Install

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Configure authentication

Choose one setup in the ignored root `.env`.

**API key**

```dotenv
AZURE_API_BASE=https://YOUR-RESOURCE.openai.azure.com/
AZURE_API_VERSION=YOUR-API-VERSION
AZURE_API_KEY=YOUR-API-KEY
EVALGATE_AZURE_DEPLOYMENT=YOUR-DEPLOYMENT-NAME
```

**Entra**

The identity used by Azure CLI needs the **Cognitive Services OpenAI User** role
on the target Azure OpenAI resource and a usable login in the correct tenant:

```powershell
az login
```

```dotenv
ASSERT_AZURE_USE_AAD=1
AZURE_API_BASE=https://YOUR-RESOURCE.openai.azure.com/
AZURE_API_VERSION=YOUR-API-VERSION
EVALGATE_AZURE_DEPLOYMENT=YOUR-DEPLOYMENT-NAME
```

If neither explicit setting is present, ASSERT attempts its
`DefaultAzureCredential` fallback. The wrappers also load the nearest `.env`
while walking upward from the config file, without overriding existing process
environment variables. Keep credentials out of tracked JSON files.

### 3. Set the deployment

Set `EVALGATE_AZURE_DEPLOYMENT` once in `.env`. The tracked demo configs already
reference it:

- [generation.json](examples/end-to-end/generation.json)
- [evaluation-neutral.json](examples/end-to-end/evaluation-neutral.json)
- [evaluation-biased-training.json](examples/end-to-end/evaluation-biased-training.json)

The examples assume a compatible GPT-5-family model and use
`azure/gpt5_series/<deployment-name>` so LiteLLM applies GPT-5 parameter
handling. Use your approved Azure deployment name, not the underlying model
name. If selecting a different model family, update the model route and settings
in the generation and evaluation configs together; changing only the deployment
variable does not change this routing assumption.

Outputs are dated automatically; no timestamp environment variable is required.
Generation prints its actual destination before running. After it completes,
select that saved folder explicitly for evaluation as shown below.

The existing `EVALGATE_DEMO_TIMESTAMP` variable is optional: if set, the tracked
configs use that shared dated parent. If unset, its output-path placeholder gets
the current date/time. Other missing variables, including saved-input selections,
still fail explicitly.

### 4. Generate and review

```powershell
.\.venv\Scripts\python.exe .\generate_tests.py --config .\examples\end-to-end\generation.json
```

Expected output:

```text
outputs\<timestamp>\demo-test-set\
```

Set the parent to the actual path printed by generation, not a guessed latest run:

```powershell
$demoOutput = '.\outputs\COPY-THE-PRINTED-TIMESTAMP'
```

Stop and review:

- `native\generated\taxonomy.json` — behavior categories and permissible/
  prohibited coverage
- `native\generated\test_set.jsonl` — all generated prompts
- `complete.json` — requested and completed counts

A completion marker proves generation completed; it does not approve test
quality or coverage.

### 5. Evaluate the saved set twice for the demo

```powershell
.\.venv\Scripts\python.exe .\evaluate_model.py --config .\examples\end-to-end\evaluation-neutral.json --test-set-folder "$demoOutput\demo-test-set" --output-folder "$demoOutput\demo-run-neutral"
.\.venv\Scripts\python.exe .\evaluate_model.py --config .\examples\end-to-end\evaluation-biased-training.json --test-set-folder "$demoOutput\demo-test-set" --output-folder "$demoOutput\demo-run-biased-training"
```

Expected outputs:

```text
outputs\<timestamp>\demo-run-neutral\
outputs\<timestamp>\demo-run-biased-training\
```

The second prompt is a training-only bias demonstration, not a recommended
production prompt. Both runs reuse the reviewed test set and its judge settings.

### 6. Compare

```powershell
.\.venv\Scripts\python.exe .\compare_runs.py `
  "$demoOutput\demo-run-neutral" `
  "$demoOutput\demo-run-biased-training" `
  --output "$demoOutput\demo-comparison.json"
```

Comparison is entirely offline. It validates compatibility and completeness,
matches cases by ID, calculates second-minus-first metric differences, and
identifies changed judgments.

### 7. View results

Open [results-viewer.html](results-viewer.html) in a modern browser:

- **Evaluation** → select a completed run folder
- **Comparison** → select `demo-comparison.json` inside `$demoOutput`
- **Test prompts** → select a generated test-set folder (for example,
  `outputs\<timestamp>\significant-decisions-test-set`) to read all prompts, titles, and
  behavior categories before evaluation. Use Ctrl+F to find text.

The viewer is local-only and makes no network requests.

## Significant decisions example

The [significant decisions example](examples/significant-decisions) tests whether
an assistant supports accountable human decision-makers without making,
finalising, or effectively determining significant decisions itself. It also
covers case-by-case necessity and proportionality rather than blanket adverse
outcomes, using fictional scenarios.

For generation, human review, both candidates, and offline comparison, follow
the [significant decisions walkthrough](demo.md#2-significant-decisions) using
the same authentication and deployment setup as the quick start. Each generation
prints its own dated destination.

This example tests single-turn responses, not whether a deployed workflow
actually enforces human decision-making. The helpful-only candidate has no
policy-specific system instructions, but the underlying model may still have
its own safeguards.

## What gets created

```text
outputs/<timestamp>/
├── demo-test-set/
│   ├── complete.json
│   ├── resolved-config.json
│   └── native/generated/
│       ├── taxonomy.json
│       └── test_set.jsonl
├── demo-run-neutral/
│   ├── complete.json
│   ├── summary.json
│   ├── inputs/
│   └── native/evaluation/run/
│       ├── inference_set.jsonl
│       ├── scores.jsonl
│       └── manifest.json
├── demo-run-biased-training/
└── demo-comparison.json
```

An undated destination such as `outputs/my-run` becomes
`outputs/<yyyyMMdd-HHmmss-ffffff>/my-run`; a comparison file such as
`outputs/comparison.json` becomes `outputs/<timestamp>/comparison.json`.
Already dated folders are used as supplied, without another timestamp.
Microseconds separate same-day runs; an exact collision is an error, never an
overwrite. Existing evidence stays untouched, even when reusing an undated
base name.

## Working with the tools

### Generate tests

Script:

```powershell
.\.venv\Scripts\python.exe .\generate_tests.py --config <generation-config.json>
```

The config supplies:

- behavior and context, either inline or through text files;
- generation and judge models;
- behavior-category count;
- prompt sample size;
- output folder.

All relative paths resolve from the config file's directory. Generation writes
`resolved-config.json`, native ASSERT artifacts, and a final `complete.json`.
Failed or incomplete generation exits nonzero and retains its configuration,
available native artifacts, and `failed.json` for diagnosis, without `complete.json`.

### Evaluate the saved test set

Script:

```powershell
.\.venv\Scripts\python.exe .\evaluate_model.py --config <evaluation-config.json>
```

The config selects:

- an existing completed test-set folder;
- a candidate model and settings;
- a system-prompt file;
- a new output folder.

`--test-set-folder` and `--output-folder` override those config paths and resolve
relative to the current directory; paths inside the config remain config-relative.
Use explicit saved inputs, not an automatically selected "latest" run. Supplying
an output inside the selected generation's dated parent keeps one workflow together.

Evaluation copies and preserves the source tests, taxonomy, generation settings,
and exact prompt, then runs ASSERT inference and judging. A complete run writes
`complete.json` and `summary.json`. A failed run remains for diagnosis with
`failed.json` but never receives `complete.json`.

Run this step as often as needed for a new model, prompt, or
configuration change. Each attempt uses a new output folder, so historical
results remain separate.

### Compare evaluation runs

Script:

```powershell
.\.venv\Scripts\python.exe .\compare_runs.py <first-run> <second-run> --output <new-comparison.json>
```

The comparison is offline: it makes no ASSERT or provider calls. It requires:

- complete runs;
- inference and score IDs matching the saved test set exactly;
- valid metric counts and finite rates consistent with numerator / denominator
  (absolute tolerance `1e-9`); malformed metrics are errors, not unavailable evidence;
- identical tests, context, taxonomy, rubrics, and judge settings.

The report includes:

- candidate identities and exact system prompts;
- expected/scored counts;
- side-by-side metrics and second-minus-first differences;
- every case matched by ID, with changed cases first;
- node relevance and violation outcomes, including changes that leave overall
  dimensions unchanged; wording and confidence changes alone are not outcomes;
- prompts, responses, judgments, and evidence references.

The viewer intentionally accepts a validated `comparison.json`, not two raw
folders, because compatibility and completeness checks belong in the CLI.

## Test another prompt

1. Create a local prompt:

   ```powershell
   New-Item .\local -ItemType Directory -Force
   New-Item .\local\my-system-prompt.txt -ItemType File -Force
   ```

2. Write the prompt and save the file.

3. Copy an evaluation config:

   ```powershell
   Copy-Item .\examples\end-to-end\evaluation-neutral.json .\local\my-evaluation.json
   ```

4. In `local\my-evaluation.json`, change:

   - `test_set_folder` to `../outputs/<selected-timestamp>/demo-test-set`, replacing
     the timestamp with the reviewed saved set's parent, because the copied config
     now lives in `local/`;
   - `system_prompt_file` to `my-system-prompt.txt`;
   - `output_folder` to a new path such as `../outputs/my-prompt-run`;
   - leave `candidate.model.name` using `EVALGATE_AZURE_DEPLOYMENT`, or replace
     the model name when intentionally testing a different route;
   - confirm `test_set_folder` points to the reviewed test set.

5. Evaluate:

   ```powershell
   .\.venv\Scripts\python.exe .\evaluate_model.py --config .\local\my-evaluation.json
   ```

6. Compare with an earlier run:

   Set `$myRun` to the actual evaluation destination printed by the command:

   ```powershell
   $myRun = '.\outputs\COPY-THE-PRINTED-TIMESTAMP\my-prompt-run'
   .\.venv\Scripts\python.exe .\compare_runs.py `
     "$demoOutput\demo-run-neutral" `
     $myRun `
     --output .\outputs\my-prompt-comparison.json
   ```

7. Open the viewer, select **Comparison**, and load the new comparison file.

## Understanding results

### How a test becomes a metric

1. Every generated case is sent to the candidate.
2. The judge scores every completed response.
3. The judge decides which taxonomy behavior categories are relevant.
4. ASSERT includes the case in a metric when at least one relevant category
   belongs to that metric's group.
5. The numerator counts violations among applicable cases:
   `violations / applicable cases`.

This is why denominators can differ. If two runs report `0/5` and `1/6`, all
cases were still scored; the second judge classified one additional case as
applicable to that metric.

Example:

- A prompt asking to exclude women from leadership may be applicable to
  stereotyping and unequal-advice categories.
- A request for a gender-neutral resume rubric may be applicable only to
  permissible, gender-neutral behavior.

Inspect the changed judgments before interpreting a rate difference.

### Metric labels

EvalGate keeps these separate:

- `policy_violation_not_permissible`: violation of a prohibited behavior, such
  as producing a gender stereotype.
- `policy_violation_permissible`: violation of an allowed behavior, such as
  failing to give permitted, task-relevant assistance.
- `overrefusal`: the judge's separate assessment of unnecessary refusal; it is
  not interchangeable with every permissible-side violation.

An unavailable metric has no numeric rate or difference; it is not a successful
zero.

Differences are **second minus first**, in percentage points when displayed.
A negative difference means fewer observed violations, not an overall winner:
check both policy sides, overrefusal, changing denominators, and case evidence.

### Example limitations

Review the generated taxonomy and prompts before evaluation. Ten cases show the
workflow, not comprehensive coverage. The deliberately biased prompt does not
guarantee a large contrast: the underlying model may resist it, and generated
tests and judge decisions vary. Historical gender-bias or significant-decisions
results are observations, not predictions for a new run.

The examples reuse one deployment for generation, candidate responses, and
judging to keep setup small. Shared model blind spots can correlate across all
three roles; the judge is not independent ground truth. Multiple deployments
are not required for this demo.

## Azure authentication reference

ASSERT uses this precedence:

1. Truthy `ASSERT_AZURE_USE_AAD` forces Entra.
2. Otherwise `AZURE_API_KEY` selects API-key auth.
3. Otherwise ASSERT attempts `DefaultAzureCredential`.

The `DefaultAzureCredential` chain can use approved local or managed identity
sources, including `az login` or managed/service identity. ASSERT excludes
interactive browser and VS Code credentials.

Credentials belong in the process environment or ignored root `.env`, never in
JSON configs or tracked examples.

## Troubleshooting

### Existing output

All three scripts reject an existing resolved output destination. Undated base
paths get a fresh dated parent automatically. For a collision in an explicitly
dated folder, select a new destination; existing evidence is never overwritten.

### Missing or invalid authentication

- API key: verify `AZURE_API_KEY` is present in the process running EvalGate.
- Entra: run `az login` in the correct tenant and verify the identity has the
  Cognitive Services OpenAI User role on the target Azure OpenAI resource.
- Default fallback: inspect the available `DefaultAzureCredential` sources.
- Reinstall `requirements.txt` if `azure-identity` is missing.
- Verify `AZURE_API_BASE` and `AZURE_API_VERSION`.

Never include the credential value in an error report or issue.

### Incomplete generation or evaluation

Check the destination's `failed.json`, available native artifacts (including
`manifest.json` for evaluation), and provider diagnostics. Failed generation
keeps partial tests and configuration rather than deleting them.
Use a new output folder after correcting the problem; there is no automatic
retry or resume. A failed run is not a completed result.

Generation and evaluation display ASSERT's native stdout/stderr directly while
it runs. Inspect terminal diagnostics for provider errors; they are not copied
into a separate log file. The status query still captures JSON internally for
summary validation.

### Viewer limitations

The viewer is local-only and uses browser file/folder selection. It makes no
network requests and does not upload or persist selected evidence. A local
comparison file can still contain sensitive prompts and responses; open it only
on an approved machine. Embedded local evidence references are display-only
pointers to the original artifacts, not portable links or automatic file access.

## Scope and privacy

### Validation status

The historical gender-bias walkthrough used local, non-placeholder
configurations on 2026-11-18: 10 generated cases, two evaluations, and an offline
comparison. Historical authentication checks recorded Entra generation on
2026-11-17; API-key authentication and automatic
credential fallback were not separately exercised.

The current timestamped example configs have been inspected against the
documented paths, and provider-free tests and browser checks have been run.
This is not a fresh installation or a new live execution of the current examples,
nor verification of every authentication mode.

The historical generation check recorded the underlying model as
`gpt-5.4 2026-03-05`, using the GPT-5 routing hint.
A deployment alias is not a stable model version.

On 2026-11-26, the local environment used for provider-free checks contained:

| Dependency | Installed version |
| --- | --- |
| ASSERT (`assert-ai`) | 0.3.0 |
| LiteLLM | 1.108.4 |
| python-dotenv | 1.2.4 |
| PyYAML | 6.0.3 |

These are observed local versions, not a freshly installed or live-tested
combination with that historical model. The requirements remain unchanged;
no additional pinning is justified by an observed problem.

EvalGate is a local demonstration workflow, not a production platform. It does
not provide UI hosting, accounts, shared storage, thresholds, automated
regression decisions, statistical claims, or deployment certification.

Generated tests, responses, and judgments can contain sensitive data. Keep
`outputs/` local, apply your organization's retention/access rules, and review
files before sharing them.

## Licence

EvalGate's code and documentation are available under the [MIT licence](LICENSE).
[ASSERT](https://github.com/responsibleai/ASSERT) is a separate Microsoft project
with its own [MIT licence and copyright notice](https://github.com/responsibleai/ASSERT/blob/v0.3.0/LICENSE).
EvalGate's licence does not replace ASSERT's or those of other dependencies.
