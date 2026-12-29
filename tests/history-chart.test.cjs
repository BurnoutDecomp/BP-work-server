const assert = require("node:assert/strict");
const test = require("node:test");
const history = import("../bp_work_server/static/b5-ui/history-chart.js");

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


test("both history scopes use the ring's counts and denominators", async () => {
  const { matchingPoints, matchingSeries, seriesValue } = await history;
  const [point] = matchingPoints([{
    functions: 8, exact: 4, nonmatching: 2, missing: 2, sdk: 2, unnamed: 2,
    exact_bytes: 300, bytes: 600, matched_bytes: 400, image_bytes: 1000,
  }]);
  const values = (scope, shares) => Object.fromEntries(
    matchingSeries(scope).map(sr => [sr.key, seriesValue(point, sr, shares)])
  );
  const game = values("game", false), whole = values("all", false);
  assert.deepEqual(game, { exact_bytes: 300, bytes: 600, exact: 4, compiled: 6,
    nonmatching: 2, missing: 2, functions: 8 });
  assert.deepEqual(whole, { exact_bytes: 400, bytes: 1000, exact: 6, compiled: 8,
    nonmatching: 2, missing: 2, functions: 12, sdk: 2, unnamed: 2 });
  assert.equal(values("game", true).exact_bytes, 50);
  assert.equal(values("all", true).exact_bytes, 40);
  assert.equal(values("game", true).compiled, 75);
  assert.equal(values("all", true).compiled, 800 / 12);
  assert.equal(values("game", true).missing, 25);
  assert.equal(values("all", true).missing, 200 / 12);
});

test("incomplete reports never substitute source coverage for whole-executable data", async () => {
  const { matchingPoints, matchingSeries, seriesValue } = await history;
  const [old, zero] = matchingPoints([
    { bytes: 500, exact_bytes: 250, exact: 2, functions: 4 },
    { functions: 5, exact: 2, sdk: 0, unnamed: 0, image_bytes: 0, matched_bytes: 0 },
  ]);
  const [matchedBytes, , matchedFunctions] = matchingSeries("all");
  assert.equal(seriesValue(old, matchedBytes, false), null);
  assert.equal(seriesValue(old, matchedFunctions, true), null);
  assert.equal(seriesValue(zero, matchedBytes, true), null);
  assert.equal(seriesValue(zero, matchedFunctions, true), 40);
});
