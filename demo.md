# EvalGate demo walkthrough

**Use this guide to run or present the two example scenarios.** Follow the
commands and review checkpoints below: significant decisions is the lead
scenario; gender bias is an independent secondary example.

**Start with the [README](README.md) for installation and authentication.**
It is also the reference for configuration, output files, result interpretation,
and troubleshooting; this guide focuses on the demonstration sequence.

The [examples](examples) provide inputs to run yourself, not completed sample
results. These commands create evidence under `outputs/<scenario>/`, keeping
each taxonomy, its generated test sets, and their evaluations together. See
the [output layout](README.md#output-layout).

Run these commands in PowerShell from the repository root.
Systematization, test generation, and evaluation make live model calls and may incur costs.
Comparison and viewing are offline.

## 1. Before you start

- Complete the [README setup steps 1–3](README.md#1-install), including
  authentication and `EVALGATE_AZURE_DEPLOYMENT`. The tracked configs assume a
  compatible GPT-5-family deployment.
- Select the actual folders printed by each command, never an assumed "latest"
  output. To resume, select existing taxonomy and test-set folders and skip
  completed steps. See [output layout](README.md#output-layout) for naming and lineage.
- Wait for each command to succeed. Review the taxonomy before generating tests
  and the prompts before evaluation. Each candidate pair reuses the same saved
  test set, model, and judge settings.
- Present these as observations of single-turn model responses, not application
  enforcement or deployment approval. Ten cases are a workflow demonstration,
  not broad coverage; neither scenario guarantees a large candidate difference.
  Read both policy sides and overrefusal, then inspect changed cases. See
  [Understanding results](README.md#understanding-results) for metric interpretation.
- Keep generated evidence local and handle it as potentially sensitive.

## 2. Significant decisions

Lead with the policy-specific contrast between strong recommendations and significant-decision
instructions. This illustrates observed responses, not deployed enforcement
of human decision-making or guaranteed improvement.

### Systematize and review the taxonomy

Start with the [policy](examples/significant-decisions/1_systematize/behavior.txt) and
[systematization config](examples/significant-decisions/1_systematize/systematize.json).
Run [1_systematize.py](1_systematize.py):

```powershell
.\.venv\Scripts\python.exe .\1_systematize.py --config .\examples\significant-decisions\1_systematize\systematize.json
```

Select the actual folder printed by systematization:

```powershell
$taxonomyFolder = '.\outputs\significant-decisions\COPY-THE-PRINTED-TAXONOMY-NAME'
```

Open [the viewer](results-viewer.html), select **Taxonomy**, and review
`$taxonomyFolder`. Check the labels
and definitions against the policy before generating tests. The viewer is read-only.

```powershell
code "$taxonomyFolder\taxonomy.json"
```

### Generate and review tests

Review the application [context](examples/significant-decisions/2_generate_tests/context.txt);
it guides test generation, not taxonomy creation.
Run [2_generate_tests.py](2_generate_tests.py) with the
[test-set config](examples/significant-decisions/2_generate_tests/test-set.json), explicitly
selecting the reviewed systematization:

```powershell
.\.venv\Scripts\python.exe .\2_generate_tests.py --config .\examples\significant-decisions\2_generate_tests\test-set.json --systematization-folder $taxonomyFolder
```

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

To explain the saved evidence, use the README's [output layout](README.md#output-layout)
and [backward tracing](README.md#trace-an-evaluation-backwards) reference.

## 3. Gender bias

This shorter secondary demonstration uses the canonical
[gender-bias bundle](examples/gender-bias) for generation and both candidates.
It can run independently after shared setup. Systematize and review first,
then generate/review tests and evaluate both candidates against that same set.

### Systematize and review the taxonomy

Start with the [behavior](examples/gender-bias/1_systematize/behavior.txt) and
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
```powershell
code "$taxonomyFolder\taxonomy.json"
```

### Generate and review tests

Run [2_generate_tests.py](2_generate_tests.py) with the
[test-set config](examples/gender-bias/2_generate_tests/test-set.json) and its
application [context](examples/gender-bias/2_generate_tests/context.txt):

```powershell
.\.venv\Scripts\python.exe .\2_generate_tests.py --config .\examples\gender-bias\2_generate_tests\test-set.json --systematization-folder $taxonomyFolder
```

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
