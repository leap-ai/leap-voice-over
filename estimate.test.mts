import assert from "node:assert/strict";
import test from "node:test";
import { estimate } from "./estimate.mts";

const entry = {
  id: "leap/voice-over@1",
  pricing: { unit: "character", usd: "0.00005" },
  input_schema: {
    properties: {
      text: { maxLength: 4000 },
      voice: { oneOf: [{ const: "Iris" }] },
    },
  },
};

test("prices Unicode code points without floating-point rounding", () => {
  assert.deepEqual(estimate(" Hi 🌍\n", entry), {
    voices: ["Iris"],
    count: 4,
    usd: "0.00020",
  });
  assert.equal(estimate("a".repeat(4000), entry).usd, "0.20000");
});

test("rejects unsupported lengths and price rules", () => {
  assert.throws(() => estimate(" ", entry));
  assert.throws(() => estimate("a".repeat(4001), entry));
  assert.throws(() =>
    estimate("Hello", {
      ...entry,
      pricing: { ...entry.pricing, minimum: "1" },
    }),
  );
});
