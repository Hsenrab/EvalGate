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
        addEventListener() {}, setAttribute() {}
      });
      return elements.get(selector);
    }
  }
});
vm.runInContext(script, context);
const readRun = vm.runInContext("readNativeRun", context);
const compare = vm.runInContext("compareNativeRuns", context);
const renderSummary = vm.runInContext("renderSummary", context);
const renderComparison = vm.runInContext("renderComparison", context);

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
  elements.get("#folder").files = [
    { name: "taxonomy.json", webkitRelativePath: "suite/taxonomy.json", text: async () => JSON.stringify(taxonomy) },
    { name: "taxonomy.json", webkitRelativePath: "suite/artifacts/systematize/v0001/taxonomy.json", text: async () => "{}" },
    { name: "taxonomy.json", webkitRelativePath: "suite/test-sets/tests/taxonomy.json", text: async () => "{}" },
    { name: "taxonomy.json", webkitRelativePath: "suite/test-sets/tests/evaluations/candidate/taxonomy.json", text: async () => "{}" }
  ];
  await vm.runInContext("renderSelectedFiles()", context);
  assert.match(elements.get("#output").innerHTML, /Review me/);
  assert.equal(elements.get("#folder-action").textContent, "Select systematization folder");
});

test("test prompt selection reads only the selected suite, not nested test sets", async () => {
  elements.get("#folder").files = [];
  vm.runInContext('setMode("test-set")', context);
  elements.get("#folder").files = [
    { name: "test_set.jsonl", webkitRelativePath: "tests/test_set.jsonl", text: async () => JSON.stringify({
      test_case_id: "case-1", seed: { description: "Current request" }
    }) },
    { name: "test_set.jsonl", webkitRelativePath: "tests/artifacts/test_set/v0001/test_set.jsonl", text: async () => "invalid" }
  ];
  await vm.runInContext("renderSelectedFiles()", context);
  assert.match(elements.get("#output").innerHTML, /Current request/);
  elements.get("#folder").files = [
    { name: "test_set.jsonl", webkitRelativePath: "taxonomy/test-sets/tests/test_set.jsonl", text: async () => "invalid" }
  ];
  await vm.runInContext("renderSelectedFiles()", context);
  assert.match(elements.get("#output").innerHTML, /Select a folder/);
});
