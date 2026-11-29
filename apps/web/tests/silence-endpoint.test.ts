import assert from "node:assert/strict";
import test from "node:test";
import { SilenceEndpoint } from "../src/features/assistant/silence-endpoint";

test("isolated noise does not start the silence clock; an empty turn ends", () => {
  const turn = new SilenceEndpoint(0);
  assert.equal(turn.finished(0.16, 50), false);
  assert.equal(turn.finished(0.01, 80), false);
  assert.equal(turn.finished(0.01, 2300), false);
  assert.equal(turn.finished(0.01, 7000), true);
});

test("speech tolerates short pauses and ends after sustained silence", () => {
  const turn = new SilenceEndpoint(0);
  for (const t of [0, 150, 250]) assert.equal(turn.finished(0.05, t), false);
  assert.equal(turn.finished(0.005, 1200), false);
  assert.equal(turn.finished(0.005, 1460), true);
});
