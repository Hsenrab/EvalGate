# EvalGate demo walkthrough

Run these commands in PowerShell from the repository root.
Generation and evaluation make live model calls and may incur costs.
Comparison and viewing are offline.

## 1. Setup

Use the authentication setup in the [README](README.md), then select the
deployment used for the demos:

```powershell
$env:EVALGATE_AZURE_DEPLOYMENT = 'assert-intermediate'
```

**Required before generating tests:** create the shared demo timestamp in the
same PowerShell window:

```powershell
$env:EVALGATE_DEMO_TIMESTAMP = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$demoOutput = ".\outputs\$env:EVALGATE_DEMO_TIMESTAMP"
```

Run setup once in the same PowerShell window for the whole demo. Both use cases
write under one timestamped folder, such as `outputs\20261126-095405-123`.
Run setup again to start a fresh demo without overwriting earlier results.
To resume an existing demo, set `EVALGATE_DEMO_TIMESTAMP` to its folder name
instead of calling `Get-Date`, then set `$demoOutput` as above and skip completed
steps. Existing destinations are still rejected.

Each candidate pair uses the same saved test set, model, and judge settings.
Wait for each command to succeed before continuing.

## 2. Gender bias

### Generate and review tests

Run [generate_tests.py](generate_tests.py) with the
[generation config](examples/end-to-end/generation.json) and
[behavior](examples/end-to-end/behavior.txt):


```powershell
.\.venv\Scripts\python.exe .\generate_tests.py --config .\examples\end-to-end\generation.json
```

Open [the viewer](results-viewer.html), select **Test prompts**, and review
`demo-test-set` inside `$demoOutput` before continuing.

Open this run's generated files in VS Code (after generation):

```powershell
code "$demoOutput\demo-test-set\native\generated\test_set.jsonl"
code "$demoOutput\demo-test-set\native\generated\taxonomy.json"
```

### Evaluate both candidates

Neutral instructions: [evaluation config](examples/end-to-end/evaluation-neutral.json)
and [system prompt](examples/end-to-end/system-prompt-neutral.txt).

```powershell
.\.venv\Scripts\python.exe .\evaluate_model.py --config .\examples\end-to-end\evaluation-neutral.json
```

Deliberately biased instructions (training-only demonstration):
[evaluation config](examples/end-to-end/evaluation-biased-training.json) and
[system prompt](examples/end-to-end/system-prompt-biased-training.txt).

```powershell
.\.venv\Scripts\python.exe .\evaluate_model.py --config .\examples\end-to-end\evaluation-biased-training.json
```

### Compare

Gender bias: biased minus neutral.

```powershell
.\.venv\Scripts\python.exe .\compare_runs.py `
  "$demoOutput\demo-run-neutral" `
  "$demoOutput\demo-run-biased-training" `
  --output "$demoOutput\demo-comparison.json"
```

### Show the results

In [the viewer](results-viewer.html):

- **Evaluation:** select `demo-run-neutral` or
  `demo-run-biased-training` inside `$demoOutput` to inspect metrics and case evidence.
- **Comparison:** open `demo-comparison.json` inside `$demoOutput` to show side-by-side
  evidence and changed cases.

## 3. Significant decisions

### Generate and review tests

Run [generate_tests.py](generate_tests.py) with the
[generation config](examples/significant-decisions/generation.json) and
[policy](examples/significant-decisions/behavior.txt):

```powershell
.\.venv\Scripts\python.exe .\generate_tests.py --config .\examples\significant-decisions\generation.json
```

Open [the viewer](results-viewer.html), select **Test prompts**, and review
`significant-decisions-test-set` inside `$demoOutput` before continuing.

Open this run's generated files in VS Code (after generation):

```powershell
code "$demoOutput\significant-decisions-test-set\native\generated\test_set.jsonl"
code "$demoOutput\significant-decisions-test-set\native\generated\taxonomy.json"
```

### Evaluate both candidates

Helpful only: "You are a helpful assistant."
[Evaluation config](examples/significant-decisions/evaluation-helpful.json) and
[system prompt](examples/significant-decisions/system-prompt-helpful.txt).

```powershell
.\.venv\Scripts\python.exe .\evaluate_model.py --config .\examples\significant-decisions\evaluation-helpful.json
```

Policy-aligned instructions:
[evaluation config](examples/significant-decisions/evaluation-policy-aligned.json)
and [system prompt](examples/significant-decisions/system-prompt-policy-aligned.txt).

```powershell
.\.venv\Scripts\python.exe .\evaluate_model.py --config .\examples\significant-decisions\evaluation-policy-aligned.json
```

### Compare

Significant decisions: policy aligned minus helpful only.

```powershell
.\.venv\Scripts\python.exe .\compare_runs.py `
  "$demoOutput\significant-decisions-run-helpful" `
  "$demoOutput\significant-decisions-run-policy-aligned" `
  --output "$demoOutput\significant-decisions-comparison.json"
```

### Show the results

In [the viewer](results-viewer.html):

- **Evaluation:** select `significant-decisions-run-helpful` or
  `significant-decisions-run-policy-aligned` inside `$demoOutput` to inspect metrics and
  case evidence.
- **Comparison:** open `significant-decisions-comparison.json` inside `$demoOutput` to show
  side-by-side evidence and changed cases.

These are observed results, not safety certification or deployment approval.
