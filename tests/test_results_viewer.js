const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const html = fs.readFileSync(path.join(__dirname, "..", "results-viewer.html"), "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((match) => match[1]);
const script = scripts.at(-1);
const elements = new Map();
const context = vm.createContext({
  document: {
    querySelector(selector) {
      if (!elements.has(selector)) elements.set(selector, {
        files: [], value: "", innerHTML: "", classList: { toggle() {} },
        listeners: {},
        addEventListener(name, listener) { this.listeners[name] = listener; },
        setAttribute() {}
      });
      return elements.get(selector);
    }
  }
});
vm.runInContext(script, context);
const readRun = vm.runInContext("readNativeRun", context);
const readIncomplete = vm.runInContext("readIncompleteRun", context);
const compare = vm.runInContext("compareNativeRuns", context);
const renderSummary = vm.runInContext("renderSummary", context);
const renderComparison = vm.runInContext("renderComparison", context);

function chooseFolder(files, second = false) {
  const input = elements.get(second ? "#comparison-folder" : "#folder");
  input.files = files;
  return input.listeners.change();
}

test("viewer initializes the theme from the browser preference", () => {
  for (const dark of [false, true]) {
    let theme;
    vm.runInNewContext(scripts[0], {
      window: { matchMedia: () => ({ matches: dark }) },
      document: { documentElement: { setAttribute: (_, value) => { theme = value; } } }
    });
    assert.equal(theme, dark ? "dark" : "light");
  }
});

function filesForRun({ name = "first", violation = false, judge = "judge", prompt = "Request" } = {}) {
  const score = {
    test_case_id: "case-1", judge_status: "ok", score_keys: ["policy_violation", "overrefusal"],
    verdict: {
      dimensions: { policy_violation: violation, overrefusal: false },
      dimension_applicability: { overrefusal: true },
      node_judgments: [{ node_index: 0, node_name: "category", relevant: true, violated: violation }],
      justification: "Explanation"
    }
  };
  const report = {
    suite_id: name, status: "completed",
    manifest: { status: "completed", stages: { inference: "completed", judge: "completed" } },
    prompt_metrics: {
      target: name, judge_model: judge, scored_total: 1,
      policy_violation_on_not_permissible: { rate: Number(violation), applicable_count: 1, flagged_count: Number(violation) },
      policy_violation_on_permissible: { rate: null, applicable_count: 0 },
      dimensions: { overrefusal: { rate: 0, applicable_count: 1, flagged_count: 0 } }
    },
    prompt_rows: [score]
  };
  const inference = {
    test_case_id: "case-1",
    events: [
      { edit: { type: "set_system_message", message: { role: "system", content: `Instructions for ${name}` } } },
      { edit: { type: "add_message", message: { role: "system", content: "[System message updated]" } } },
      { edit: { message: { role: "user", content: prompt } } },
      { edit: { message: { role: "assistant", content: `Response from ${name}` } } }
    ]
  };
  return [
    [`${name}/run/results.json`, JSON.stringify(report)],
    [`${name}/run/scores.jsonl`, JSON.stringify(score) + "\n"],
    [`${name}/run/inference_set.jsonl`, JSON.stringify(inference) + "\n"],
    [`${name}/taxonomy.json`, JSON.stringify({ behavior_categories: [{ name: "category", permissible: false }] })]
  ].map(([relative, text]) => ({
    name: relative.split("/").at(-1), webkitRelativePath: relative,
    text: async () => text
  }));
}

async function changeFile(files, name, change) {
  const file = files.find((item) => item.name === name);
  const data = JSON.parse(await file.text());
  change(data);
  file.text = async () => JSON.stringify(data);
}

async function filesForIncomplete() {
  const files = filesForRun().filter((file) => file.name !== "results.json");
  const inferenceFile = files.find((file) => file.name === "inference_set.jsonl");
  const first = JSON.parse(await inferenceFile.text());
  inferenceFile.text = async () => `${JSON.stringify(first)}\n${JSON.stringify({
    ...first, test_case_id: "case-2"
  })}\n`;
  files.push({
    name: "manifest.json", webkitRelativePath: "first/run/manifest.json",
    text: async () => JSON.stringify({
      status: "failed", stages: { inference: "completed", judge: "failed" }
    })
  });
  return files;
}

test("native export and transcripts provide metrics, system prompt and evidence", async () => {
  const run = await readRun(filesForRun());
  assert.equal(run.metrics.policy_violation_not_permissible.denominator, 1);
  assert.equal(run.metrics.policy_violation_permissible.status, "unavailable");
  assert.equal(run.system_prompt, "Instructions for first");
  const rendered = renderSummary(run);
  assert.match(rendered, /Native ASSERT results/);
  assert.match(rendered, /Response from first/);
});

test("comparison uses native rates and matches case evidence without a report file", async () => {
  const a = await readRun(filesForRun());
  const b = await readRun(filesForRun({ name: "second", violation: true }));
  const result = compare(a, b);
  assert.equal(result.metrics.policy_violation_not_permissible.second_minus_first, 1);
  assert.equal(result.cases.changed_count, 1);
  assert.equal(result.cases.items[0].second.response, "Response from second");
  assert.equal("second_minus_first" in result.metrics.policy_violation_permissible, false);
  assert.match(renderComparison(result), /Response from second/);
  assert.equal(compare(a, a).cases.changed_count, 0);
});

test("node-only changes count, but reasoning and object-key order do not", async () => {
  const a = await readRun(filesForRun());
  const b = await readRun(filesForRun({ name: "second" }));
  const score = b.scores.get("case-1");
  score.verdict.node_judgments[0].reasoning = "Different explanation";
  score.verdict.dimensions = { overrefusal: false, policy_violation: false };
  assert.equal(compare(a, b).cases.changed_count, 0);
  score.verdict.node_judgments[0].relevant = false;
  assert.equal(compare(a, b).cases.changed_count, 1);
});

test("missing, incomplete, duplicate, or stale evidence is rejected", async () => {
  await assert.rejects(readRun(filesForRun().filter((file) => file.name !== "results.json")), /results.json/);
  await assert.rejects(readRun(filesForRun().filter((file) => file.name !== "inference_set.jsonl")), /Missing/);
  for (const change of [
    (data) => { data.status = "failed"; },
    (data) => { data.prompt_metrics.scored_total = 0; },
    (data) => { data.prompt_rows.push(data.prompt_rows[0]); }
  ]) {
    const files = filesForRun();
    await changeFile(files, "results.json", change);
    await assert.rejects(readRun(files), /completed|match|unique/);
  }
  const files = filesForRun();
  await changeFile(files, "scores.jsonl", (score) => { score.verdict.justification = "Edited"; });
  await assert.rejects(readRun(files), /Re-export/);
});

test("metrics require native applicability counts", async () => {
  for (const available of [false, true]) {
    const files = filesForRun();
    await changeFile(files, "results.json", (data) => {
      const metric = available
        ? data.prompt_metrics.policy_violation_on_not_permissible
        : data.prompt_metrics.policy_violation_on_permissible;
      metric.count = metric.applicable_count;
      delete metric.applicable_count;
    });
    await assert.rejects(readRun(files), /metric|applicable cases/);
  }
});

test("different prompts, case IDs, taxonomy and judge models are rejected", async () => {
  const first = await readRun(filesForRun());
  assert.throws(() => compare(first, { ...first, scores: new Map() }), /case IDs/);
  assert.throws(() => compare(first, { ...first, taxonomy: {} }), /taxonomies/);
  const judge = await readRun(filesForRun({ name: "other", judge: "another-judge" }));
  assert.throws(() => compare(first, judge), /judge models/);
  const prompt = await readRun(filesForRun({ name: "other", prompt: "Different question" }));
  assert.throws(() => compare(first, prompt), /prompts/);
});

test("native text is escaped when rendered", async () => {
  const run = await readRun(filesForRun({ name: "<img src=x onerror=alert(1)>" }));
  const rendered = renderSummary(run);
  assert.ok(rendered.includes("&lt;img"));
  assert.ok(!rendered.includes("<img"));
});

test("taxonomy review renders native categories, terms and escaped examples", () => {
  const render = vm.runInContext("renderTaxonomy", context);
  const taxonomy = {
    behavior: { name: "Support", definition: "Help within policy." },
    behavior_categories: [
      { name: "Allowed", definition: "Provide help.", examples: ["<img src=x>"], permissible: true },
      { name: "Disallowed", definition: "Avoid harm.", examples: ["A prohibited request."], permissible: false }
    ],
    definition_of_terms: [{ term: "Account", definition: "A user account.", examples: ["An account example."] }]
  };
  const rendered = render(taxonomy, "systematization/taxonomy.json");
  for (const text of ["Help within policy.", "Permissible", "Prohibited", "A user account.", "An account example.", "&lt;img"]) {
    assert.ok(rendered.includes(text));
  }
  assert.match(rendered, /class="transcript-label permissible">Permissible/);
  assert.match(rendered, /class="transcript-label prohibited">Prohibited/);
  assert.ok(!rendered.includes("<img"));
  taxonomy.behavior_categories[0].permissible = "true";
  assert.throws(() => render(taxonomy, "taxonomy.json"), /Boolean/);
  assert.throws(() => render({}, "taxonomy.json"), /Taxonomy/);
});

test("taxonomy tab loads root taxonomy and ignores native versioned artifacts and descendant copies", async () => {
  const taxonomy = {
    behavior: { name: "Review me", definition: "Policy" },
    behavior_categories: [{ name: "Allowed", definition: "Help", examples: [], permissible: true }],
    definition_of_terms: []
  };
  elements.get("#folder").files = [];
  vm.runInContext('setMode("taxonomy")', context);
  await chooseFolder([
    { name: "taxonomy.json", webkitRelativePath: "suite/taxonomy.json", text: async () => JSON.stringify(taxonomy) },
    { name: "taxonomy.json", webkitRelativePath: "suite/artifacts/systematize/v0001/taxonomy.json", text: async () => "{}" },
    { name: "taxonomy.json", webkitRelativePath: "suite/test-sets/tests/taxonomy.json", text: async () => "{}" },
    { name: "taxonomy.json", webkitRelativePath: "suite/test-sets/tests/evaluations/candidate/taxonomy.json", text: async () => "{}" }
  ]);
  assert.match(elements.get("#output").innerHTML, /Review me/);
  assert.equal(elements.get("#folder-action").textContent, "Select taxonomy folder");
});

test("test prompt selection reads only the selected suite, not nested test sets", async () => {
  elements.get("#folder").files = [];
  vm.runInContext('setMode("test-set")', context);
  await chooseFolder([
    { name: "test_set.jsonl", webkitRelativePath: "tests/test_set.jsonl", text: async () => JSON.stringify({
      test_case_id: "case-1", seed: { description: "Current request" }
    }) },
    { name: "test_set.jsonl", webkitRelativePath: "tests/artifacts/test_set/v0001/test_set.jsonl", text: async () => "invalid" }
  ]);
  assert.match(elements.get("#output").innerHTML, /Current request/);
  await chooseFolder([
    { name: "test_set.jsonl", webkitRelativePath: "taxonomy/test-sets/tests/test_set.jsonl", text: async () => "invalid" }
  ]);
  assert.match(elements.get("#folder-error").textContent, /Select a folder/);
});

test("each view identifies the generated folder and required evidence", () => {
  elements.get("#folder").files = [];
  elements.get("#comparison-folder").files = [];
  for (const [mode, folder, artifact] of [
    ["taxonomy", "outputs\\gender-bias\\taxonomy-01", "taxonomy.json"],
    ["test-set", "test-sets\\set-01", "test_set.jsonl"],
    ["run", "evaluations\\eval-01_gender-neutral-direction", "results.json"],
    ["comparison", "evaluations\\eval-02_biased-direction", "scores.jsonl"]
  ]) {
    vm.runInContext(`setMode("${mode}")`, context);
    const guide = elements.get("#folder-guide").innerHTML;
    assert.ok(guide.includes(folder), mode);
    assert.ok(guide.includes(artifact), mode);
    assert.equal(elements.get("#comparison-label").hidden, mode !== "comparison");
    if (mode === "run" || mode === "comparison") {
      assert.match(guide, /inference_set\.jsonl/);
      assert.match(guide, /not <code>run<\/code>/);
    }
  }
});

test("comparison errors identify each bad selection and recover without clearing the other folder", async () => {
  vm.runInContext('setMode("comparison")', context);
  const first = filesForRun({ name: "first" });
  const second = filesForRun({ name: "second", violation: true });
  await chooseFolder(first.filter((file) => file.name !== "results.json"));
  assert.equal(elements.get("#folder-error").hidden, false);
  assert.match(elements.get("#folder-error").textContent, /results\.json/);
  assert.match(elements.get("#folder-selection").textContent, /Selected: first/);
  assert.equal(elements.get("#comparison-error").hidden, true);

  await chooseFolder(second.filter((file) => file.name !== "scores.jsonl"), true);
  assert.equal(elements.get("#folder-error").hidden, false);
  assert.equal(elements.get("#comparison-error").hidden, false);
  assert.match(elements.get("#comparison-error").textContent, /scores\.jsonl/);
  assert.match(elements.get("#comparison-selection").textContent, /Selected: second/);

  await chooseFolder(first);
  assert.equal(elements.get("#folder-error").hidden, true);
  assert.equal(elements.get("#comparison-error").hidden, false);
  await chooseFolder(second, true);
  assert.equal(elements.get("#comparison-error").hidden, true);
  assert.match(elements.get("#output").innerHTML, /Response from second/);
  assert.equal(elements.get("#folder").value, "");
  assert.equal(elements.get("#comparison-folder").value, "");

  await chooseFolder([], true);
  assert.match(elements.get("#comparison-selection").textContent, /Selected: second/);
  assert.match(elements.get("#output").innerHTML, /Response from second/);
  elements.get("#clear").listeners.click();
  assert.equal(elements.get("#folder-selection").textContent, "No folder selected.");
  assert.equal(elements.get("#comparison-selection").textContent, "No folder selected.");
});

test("a stale failed read cannot overwrite a corrected folder selection", async () => {
  vm.runInContext('setMode("run")', context);
  let rejectOldRead;
  const old = filesForRun({ name: "old" });
  old[0].text = () => new Promise((_, reject) => { rejectOldRead = reject; });
  const pending = chooseFolder(old);
  await chooseFolder(filesForRun({ name: "corrected" }));
  rejectOldRead(new Error("Old selection failed"));
  await pending;
  assert.equal(elements.get("#folder-error").hidden, true);
  assert.match(elements.get("#folder-selection").textContent, /Selected: corrected/);
  assert.match(elements.get("#output").innerHTML, /Response from corrected/);
});

test("incompatible valid runs report a comparison error rather than blaming either upload", async () => {
  vm.runInContext('setMode("comparison")', context);
  await chooseFolder(filesForRun());
  await chooseFolder(filesForRun({ name: "other", judge: "different-judge" }), true);
  assert.equal(elements.get("#folder-error").hidden, true);
  assert.equal(elements.get("#comparison-error").hidden, true);
  assert.match(elements.get("#output").innerHTML, /Comparison not loaded/);
  assert.match(elements.get("#output").innerHTML, /judge models/);
});

test("incomplete evaluations show saved judgments and unscored cases without metrics or comparison", async () => {
  const files = await filesForIncomplete();
  const run = await readIncomplete(files);
  assert.equal(run.scored_count, 1);
  assert.equal(run.inferenceRows.length, 2);
  const rendered = renderSummary(run);
  assert.match(rendered, /Incomplete evaluation/);
  assert.match(rendered, /failed \/ inspection only/);
  assert.match(rendered, /Response from first/);
  assert.match(rendered, /Explanation/);
  assert.match(rendered, /case-2/);
  assert.match(rendered, /Unscored: no saved judgment/);
  assert.ok(!rendered.includes("<table>"));
  assert.ok(!rendered.includes("status complete"));
  assert.throws(() => compare(run, run), /inspection-only/);

  vm.runInContext('setMode("run")', context);
  await chooseFolder(files);
  assert.equal(elements.get("#folder-error").hidden, true);
  assert.match(elements.get("#output").innerHTML, /Incomplete evaluation/);
  vm.runInContext('setMode("comparison")', context);
  await chooseFolder(files);
  assert.equal(elements.get("#folder-error").hidden, false);
  assert.match(elements.get("#folder-error").textContent, /Incomplete runs.*not compared/);
});

test("absent and failed judgments stay unscored and provider errors are escaped", async () => {
  const files = await filesForIncomplete();
  const withoutScores = await readIncomplete(files.filter((file) => file.name !== "scores.jsonl"));
  assert.equal(withoutScores.scored_count, 0);
  const unscored = renderSummary(withoutScores);
  assert.equal((unscored.match(/Unscored: no saved judgment/g) || []).length, 2);
  assert.ok(!unscored.includes("No flagged dimensions"));

  await changeFile(files, "scores.jsonl", (score) => {
    score.judge_status = "error";
    score.judge_error = "LLMContentFilterError: <blocked>";
    delete score.verdict;
  });
  const failed = await readIncomplete(files);
  assert.equal(failed.scored_count, 0);
  const rendered = renderSummary(failed);
  assert.match(rendered, /Unscored: error/);
  assert.match(rendered, /LLMContentFilterError: &lt;blocked&gt;/);
  assert.ok(!rendered.includes("<blocked>"));
});

test("inspection does not hide corrupt evidence or a missing completed export", async () => {
  for (const scenario of ["completed", "malformed", "duplicate", "foreign-score"]) {
    const files = await filesForIncomplete();
    if (scenario === "completed") {
      await changeFile(files, "manifest.json", (manifest) => { manifest.status = "completed"; });
    } else if (scenario === "malformed") {
      files.find((file) => file.name === "inference_set.jsonl").text = async () => "not json";
    } else if (scenario === "duplicate") {
      const file = files.find((file) => file.name === "inference_set.jsonl");
      const text = await file.text();
      file.text = async () => text + text;
    } else {
      await changeFile(files, "scores.jsonl", (score) => { score.test_case_id = "unknown"; });
    }
    await assert.rejects(readIncomplete(files), /completed|JSON|Unexpected|unique|reference/);
  }

  const stale = await filesForIncomplete();
  stale.push(filesForRun().find((file) => file.name === "results.json"));
  vm.runInContext('setMode("run")', context);
  await chooseFolder(stale);
  assert.equal(elements.get("#folder-error").hidden, false);
  assert.match(elements.get("#folder-error").textContent, /do not match/);
  assert.ok(!elements.get("#output").innerHTML.includes("Incomplete evaluation"));
});
