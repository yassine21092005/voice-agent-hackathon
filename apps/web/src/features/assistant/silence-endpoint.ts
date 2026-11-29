/** Opt-in one-turn endpoint. A deliberate pause is required after sustained speech. */
export class SilenceEndpoint {
  private voiceSince?: number;
  private lastVoice?: number;
  constructor(private readonly start: number) {}

  finished(rms: number, now: number): boolean {
    if (rms >= 0.015) {
      this.voiceSince ??= now;
      if (now - this.voiceSince >= 120) this.lastVoice = now;
    } else {
      this.voiceSince = undefined;
    }
    if (now - this.start >= 30000) return true;
    return this.lastVoice === undefined ? now - this.start >= 7000 : now - this.lastVoice >= 1200;
  }
}
