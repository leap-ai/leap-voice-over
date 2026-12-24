// Run with Node.js 24.2+. Only the public catalog request leaves your machine.
import { readFile } from "node:fs/promises";

const model = "leap/voice-over@1";

type CatalogEntry = {
  id: string;
  pricing: {
    unit: string;
    usd: string;
    adds?: unknown[];
    overrides?: unknown[];
    minimum?: string;
  };
  input_schema: {
    properties: {
      text: { maxLength: number };
      voice: { oneOf: { const: string }[] };
    };
  };
};

export function estimate(script: string, entry: CatalogEntry) {
  const { pricing, input_schema } = entry;
  if (
    entry.id !== model ||
    pricing.unit !== "character" ||
    pricing.adds?.length ||
    pricing.overrides?.length ||
    pricing.minimum ||
    !/^\d+(\.\d+)?$/.test(pricing.usd)
  )
    throw Error("Check the model pricing before estimating.");

  const count = Array.from(script.trim()).length;
  if (!count || count > input_schema.properties.text.maxLength)
    throw Error("Check your script length.");
  // Keep all decimal places of the per-character rate, even below one cent.
  const [dollars, fraction = ""] = pricing.usd.split(".");
  const units = BigInt(dollars + fraction) * BigInt(count);
  const digits = units.toString().padStart(fraction.length + 1, "0");
  const usd = fraction
    ? digits.slice(0, -fraction.length) + "." + digits.slice(-fraction.length)
    : digits;
  const voices = input_schema.properties.voice.oneOf.map((v) => v.const);
  return { voices, count, usd };
}

if (import.meta.main) {
  const script = await readFile(process.argv[2] ?? "example.txt", "utf8");
  const response = await fetch(
    "https://api.tryleap.ai/v1/public/models/" + model,
    {
      signal: AbortSignal.timeout(15000),
      redirect: "error",
    },
  );
  if (!response.ok) throw Error("Catalog lookup failed " + response.status);
  const entry: CatalogEntry = await response.json();
  console.log(estimate(script, entry));
}
