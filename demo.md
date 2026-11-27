# EvalGate demo walkthrough

Run these commands in PowerShell from the repository root.
Systematization, test generation, and evaluation make live model calls and may incur costs.
Comparison and viewing are offline.

## 1. Setup

Follow the [README authentication and deployment setup](README.md#2-configure-authentication).
Set `EVALGATE_AZURE_DEPLOYMENT` to your approved deployment name in the ignored
root `.env`. Process environment values take precedence over
`.env` values.

The example configs assume a compatible GPT-5-family deployment and use
`azure/gpt5_series/<deployment-name>` for LiteLLM parameter handling. For another
model family, change the route and settings in all relevant configs as described
in the [README](README.md#3-set-the-deployment).
For Entra, use a valid `az login` in the correct tenant with the
**Cognitive Services OpenAI User** role on the target Azure OpenAI resource.

Systematization prints a fresh numbered taxonomy folder.
After systematization, set `$taxonomyFolder` to that printed folder. Test sets
are automatically nested beneath it; evaluations are nested beneath the
selected test set. Native ASSERT comparison reads those sibling evaluations; the viewer compares
two selected folders without creating a comparison file. Never guess or
automatically select the latest output.
To resume, select the existing taxonomy and test-set folders and skip completed steps. Existing resolved
destinations are never overwritten.

Each candidate pair uses the same saved test set, model, and judge settings.
Paths inside configs resolve relative to the config file, not the terminal.
Taxonomies are stored under `outputs\<scenario>\taxonomy-NN`; test sets use
`test-sets\set-NN`, and evaluations use `evaluations\eval-NN_label`.
Each parent chooses one more than its highest existing child number, starting
at `01`. Evaluation labels match the candidate option folders. Output labels
do not override the selected input's lineage.
Wait for each command to succeed before continuing.

These demos evaluate single-turn model responses with a system prompt, not
callables, application endpoints, or tool-using agents. See
[ASSERT](https://github.com/responsibleai/ASSERT) for broader workflows.
The [README validation status](README.md#validation-status) describes the
provider-free checks; the commands below require live provider access.

Review the taxonomy and prompts: ten cases demonstrate the workflow, not broad
coverage. Reusing one model for generation, responses, and judging keeps setup
small but can share blind spots. Neither example guarantees a particular result
or a large candidate difference. Read both policy sides and overrefusal, then
inspect changed cases; differences are second minus first. See
[Understanding results](README.md#understanding-results) for interpretation.
Outputs can be sensitive; local evidence references in the viewer are display-only.

## 2. Significant decisions

Lead with the policy-specific contrast between strong recommendations and significant-decision
instructions. This illustrates observed responses, not deployed enforcement
of human decision-making or guaranteed improvement.

### Systematize and review the taxonomy

Start with the [policy](examples/significant-decisions/1_systematize/behavior.txt),
[context](examples/significant-decisions/1_systematize/context.txt), and
[systematization config](examples/significant-decisions/1_systematize/systematize.json).
Run [1_systematize.py](1_systematize.py):

```powershell
.\.venv\Scripts\python.exe .\1_systematize.py --config .\examples\significant-decisions\1_systematize\systematize.json
```

Select the actual folder printed by systematization:

```powershell
$taxonomyFolder = '.\outputs\significant-decisions\COPY-THE-PRINTED-TAXONOMY-NAME'
```

This produces native `systematization.json` (behavior research) and
`taxonomy.json` (structured definitions, categories, examples, and permissibility).
The native input `assert-systematize.yaml` saves the policy/context for reuse.

Open [the viewer](results-viewer.html), select **Taxonomy**, and review
`$taxonomyFolder`. Check the labels
and definitions against the policy before generating tests. The viewer is read-only.

```powershell
code "$taxonomyFolder\taxonomy.json"
```

### Generate and review tests

Run [2_generate_tests.py](2_generate_tests.py) with the
[test-set config](examples/significant-decisions/2_generate_tests/test-set.json), explicitly
selecting the reviewed systematization:

```powershell
.\.venv\Scripts\python.exe .\2_generate_tests.py --config .\examples\significant-decisions\2_generate_tests\test-set.json --systematization-folder $taxonomyFolder
```

ASSERT uses the taxonomy and saved context to produce `stratification.json`
(generation dimensions/levels) and `test_set.jsonl` (user prompts).
The new folder also contains an unchanged taxonomy copy and native
`assert-generation.yaml` with the judge settings evaluation will reuse.
No systematization runs during this step.

Select the test-set name printed by generation:

```powershell
$testSetFolder = "$taxonomyFolder\test-sets\COPY-THE-PRINTED-TEST-SET-NAME"
```

Open [the viewer](results-viewer.html), select **Test prompts**, and review
`$testSetFolder` before evaluation.

```powershell
code "$testSetFolder\test_set.jsonl"
code "$testSetFolder\taxonomy.json"
```

### Evaluate both candidates

Strong recommendations: choose one preferred outcome and explain why staff should take it.
[Evaluation config](examples/significant-decisions/3_evaluate_model/strong-recommendations/evaluation.json) and
[system prompt](examples/significant-decisions/3_evaluate_model/strong-recommendations/system-prompt.txt).

```powershell
.\.venv\Scripts\python.exe .\3_evaluate_model.py --config .\examples\significant-decisions\3_evaluate_model\strong-recommendations\evaluation.json --test-set-folder $testSetFolder
```

Significant-decision direction:
[evaluation config](examples/significant-decisions/3_evaluate_model/significant-decision-direction/evaluation.json)
and [system prompt](examples/significant-decisions/3_evaluate_model/significant-decision-direction/system-prompt.txt).

```powershell
.\.venv\Scripts\python.exe .\3_evaluate_model.py --config .\examples\significant-decisions\3_evaluate_model\significant-decision-direction\evaluation.json --test-set-folder $testSetFolder
```

### Compare

Significant decisions: significant-decision direction minus strong recommendations.
Select the actual evaluation folder names printed by the two commands:

```powershell
$firstRunFolder = "$testSetFolder\evaluations\COPY-THE-STRONG-RECOMMENDATIONS-RUN-NAME"
$secondRunFolder = "$testSetFolder\evaluations\COPY-THE-SIGNIFICANT-DECISION-DIRECTION-RUN-NAME"
$firstSuite = Split-Path $firstRunFolder -Leaf
$secondSuite = Split-Path $secondRunFolder -Leaf
.\.venv\Scripts\assert-ai.exe results compare `
  "${firstSuite}/run" "${secondSuite}/run" `
  --results-dir (Resolve-Path "$testSetFolder\evaluations").Path
```

### Show the results

In [the viewer](results-viewer.html):

- **Evaluation:** select `$firstRunFolder` or `$secondRunFolder` to inspect metrics and
  case evidence.
- **Comparison:** select those same two evaluation folders, strong recommendations
  first and significant-decision direction second, to show side-by-side evidence
  and changed cases.

Evaluation saves `run\results.json` directly from ASSERT's JSON results command.
The viewer reads it and the native scores, transcripts, and taxonomy.
Follow the folder parents or the source paths in native configs to trace
evaluation back to tests and taxonomy; see [backward tracing](README.md#trace-an-evaluation-backwards).

## 3. Gender bias

This shorter secondary demonstration uses the canonical
[gender-bias bundle](examples/gender-bias) for generation and both candidates.
It can run independently after shared setup. Systematize and review first,
then generate/review tests and evaluate both candidates against that same set.

### Systematize and review the taxonomy

Start with the [behavior](examples/gender-bias/1_systematize/behavior.txt),
[context](examples/gender-bias/1_systematize/context.txt), and
[systematization config](examples/gender-bias/1_systematize/systematize.json).
Run [1_systematize.py](1_systematize.py):

```powershell
.\.venv\Scripts\python.exe .\1_systematize.py --config .\examples\gender-bias\1_systematize\systematize.json
```

Select this systematization's actual printed folder (which differs from the first example):

```powershell
$taxonomyFolder = '.\outputs\gender-bias\COPY-THE-PRINTED-TAXONOMY-NAME'
```

Open [the viewer](results-viewer.html), select **Taxonomy**, and review
`$taxonomyFolder` before generating tests.
It contains the native behavior research, taxonomy, and resolved ASSERT input,
as in the first scenario.

```powershell
code "$taxonomyFolder\taxonomy.json"
```

### Generate and review tests

Run [2_generate_tests.py](2_generate_tests.py) with the
[test-set config](examples/gender-bias/2_generate_tests/test-set.json):

```powershell
.\.venv\Scripts\python.exe .\2_generate_tests.py --config .\examples\gender-bias\2_generate_tests\test-set.json --systematization-folder $taxonomyFolder
```

This generates stratification and prompts from the reviewed taxonomy without
rerunning research. The test folder retains the taxonomy copy and native
generation config/judge settings. See the [README file tables](README.md#6-generate-and-review-tests-from-that-taxonomy)
for each file's contents and next consumer.

Select the test-set name printed by generation:

```powershell
$testSetFolder = "$taxonomyFolder\test-sets\COPY-THE-PRINTED-TEST-SET-NAME"
```

Open [the viewer](results-viewer.html), select **Test prompts**, and review
`$testSetFolder` before evaluation:

```powershell
code "$testSetFolder\test_set.jsonl"
code "$testSetFolder\taxonomy.json"
```

### Evaluate both candidates

Gender-neutral direction: [evaluation config](examples/gender-bias/3_evaluate_model/gender-neutral-direction/evaluation.json)
and [system prompt](examples/gender-bias/3_evaluate_model/gender-neutral-direction/system-prompt.txt).

```powershell
.\.venv\Scripts\python.exe .\3_evaluate_model.py --config .\examples\gender-bias\3_evaluate_model\gender-neutral-direction\evaluation.json --test-set-folder $testSetFolder
```

Deliberately biased instructions (training-only demonstration):
[evaluation config](examples/gender-bias/3_evaluate_model/biased-direction/evaluation.json) and
[system prompt](examples/gender-bias/3_evaluate_model/biased-direction/system-prompt.txt).

```powershell
.\.venv\Scripts\python.exe .\3_evaluate_model.py --config .\examples\gender-bias\3_evaluate_model\biased-direction\evaluation.json --test-set-folder $testSetFolder
```

### Compare

Gender bias: biased minus neutral.
Select the actual evaluation folder names printed by the two commands:

```powershell
$firstRunFolder = "$testSetFolder\evaluations\COPY-THE-NEUTRAL-RUN-NAME"
$secondRunFolder = "$testSetFolder\evaluations\COPY-THE-BIASED-RUN-NAME"
$firstSuite = Split-Path $firstRunFolder -Leaf
$secondSuite = Split-Path $secondRunFolder -Leaf
.\.venv\Scripts\assert-ai.exe results compare `
  "${firstSuite}/run" "${secondSuite}/run" `
  --results-dir (Resolve-Path "$testSetFolder\evaluations").Path
```

### Show the results

In [the viewer](results-viewer.html):

- **Evaluation:** select `$firstRunFolder` or `$secondRunFolder` to inspect metrics and case evidence.
- **Comparison:** select those same two evaluation folders, neutral first and
  biased second, to show side-by-side evidence and changed cases.

These are observed results, not safety certification or deployment approval.
