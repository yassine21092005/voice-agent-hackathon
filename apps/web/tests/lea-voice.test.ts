import assert from "node:assert/strict";
import test from "node:test";
import { leaVoice } from "../src/features/assistant/lea-voice";

const voice = (name: string, lang: string) => ({ name, lang } as SpeechSynthesisVoice);

test("Léa uses a named French voice even if the system lists a male voice first", () => {
  const denise = voice("Microsoft Denise Online", "fr-FR");
  const amelie = voice("Amélie", "fr-CA");
  assert.equal(leaVoice([voice("Thomas", "fr-FR"), amelie, denise]), denise);
  assert.equal(leaVoice([amelie]), amelie);
});

test("an unidentified or wrong-language voice leaves the written answer available", () => {
  assert.equal(leaVoice([voice("Default", "fr-FR"), voice("Julie", "en-US")]), undefined);
  assert.equal(leaVoice([]), undefined);
});
