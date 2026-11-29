// Web Speech exposes a locale and a name, but no gender. Use recognizable French voices.
const leaNames = /\b(denise|hortense|julie|amelie|amélie|audrey|aurelie|aurélie|caroline|chloe|chloé|sylvie|virginie)\b/i;

export function leaVoice(voices: SpeechSynthesisVoice[]) {
  return voices.find((v) => /^fr[-_]fr$/i.test(v.lang) && leaNames.test(v.name))
    ?? voices.find((v) => /^fr(?:[-_]|$)/i.test(v.lang) && leaNames.test(v.name));
}

export function leaUtterance(synth: SpeechSynthesis, text: string) {
  const voice = leaVoice(synth.getVoices());
  if (!voice || !text.trim()) return;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.voice = voice;
  utterance.lang = voice.lang;
  utterance.rate = 1;
  return utterance;
}

// Some browsers discover system voices asynchronously on the first call.
if (typeof window !== "undefined") window.speechSynthesis?.getVoices();
