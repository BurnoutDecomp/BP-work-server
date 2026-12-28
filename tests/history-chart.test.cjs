const assert = require("node:assert/strict");
const test = require("node:test");
const history = import("../bp_work_server/static/history-chart.js");

test("ranges count inclusive UTC days from the last measurement, not today", async () => {
  const { historyWindow } = await history;
  const points = ["2026-11-20", "2026-11-21", "2026-12-14", "2026-12-20"]
    .map(date => ({ date, time: Date.parse(date + "T18:00Z") }));
  assert.deepEqual(historyWindow(points, 30), points.slice(1));
  assert.deepEqual(historyWindow(points, 7), points.slice(2));
  assert.deepEqual(historyWindow(points, 0), points);
  assert.deepEqual(historyWindow([], 90), []);
});

test("matching history keeps exact and compiled functions separate and respects missing data", async () => {
  const { matchingPoints } = await history;
  const [first, second] = matchingPoints([
    { imported_at: "2026-12-20", exact: 25, nonmatching: 10, functions: 40, bytes: 800, exact_bytes: 420 },
    { generated_at: "2026-12-22", exact: 31, matched_bytes: 500, image_bytes: 900 },
  ]);
  assert.equal(first.exact, 25);
  assert.equal(first.compiled, 35);
  assert.equal(first.missing, 5);
  assert.equal(first.matched_bytes, undefined);
  assert.equal(second.ts, "2026-12-22");
  assert.equal(second.matched_bytes, 500);
  assert.equal(second.compiled, null);
  assert.equal(second.missing, null);
});
