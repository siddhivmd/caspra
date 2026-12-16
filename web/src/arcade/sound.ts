// Short reader beeps so the demo feels like a real machine. Fails silently without audio.
let context: AudioContext | null = null;

function tone(frequency: number, startAt: number, duration: number, type: OscillatorType) {
  if (!context) return;
  const oscillator = context.createOscillator();
  const gain = context.createGain();
  oscillator.type = type;
  oscillator.frequency.value = frequency;
  gain.gain.setValueAtTime(0.0001, startAt);
  gain.gain.exponentialRampToValueAtTime(0.18, startAt + 0.01);
  gain.gain.exponentialRampToValueAtTime(0.0001, startAt + duration);
  oscillator.connect(gain).connect(context.destination);
  oscillator.start(startAt);
  oscillator.stop(startAt + duration + 0.02);
}

export function beep(kind: "ok" | "fail") {
  try {
    context ??= new AudioContext();
    const now = context.currentTime;
    if (kind === "ok") {
      tone(880, now, 0.12, "sine");
      tone(1320, now + 0.13, 0.16, "sine");
    } else {
      tone(220, now, 0.32, "square");
    }
  } catch {
    // Audio is optional.
  }
}
