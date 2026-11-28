// Always-on voice input through the Wispr Flow API (any language).
// Records 16 kHz audio, cuts it into utterances at silences, and sends each one to /api/transcribe.
const WISPR = {
  async start(onText) {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const ctx = new AudioContext({ sampleRate: 16000 });
    const node = ctx.createScriptProcessor(4096, 1, 1);
    let buf = [], talking = false, quiet = 0;
    node.onaudioprocess = e => {
      if (speaking) { buf = []; talking = false; return; }   // ignore our own spoken replies
      const d = new Float32Array(e.inputBuffer.getChannelData(0));
      const rms = Math.sqrt(d.reduce((s, x) => s + x * x, 0) / d.length);
      if (rms > 0.02) { talking = true; quiet = 0; } else if (talking) quiet++;
      if (talking) buf.push(d);
      if (talking && quiet > 6) {                            // about 1.5 s of silence ends the utterance
        const clip = buf; buf = []; talking = false; quiet = 0;
        WISPR.send(clip, onText);
      }
    };
    ctx.createMediaStreamSource(stream).connect(node);
    node.connect(ctx.destination);
  },
  wav(chunks) {
    const n = chunks.reduce((s, c) => s + c.length, 0), b = new DataView(new ArrayBuffer(44 + n * 2));
    const w = (o, s) => [...s].forEach((c, i) => b.setUint8(o + i, c.charCodeAt(0)));
    w(0, 'RIFF'); b.setUint32(4, 36 + n * 2, true); w(8, 'WAVEfmt '); b.setUint32(16, 16, true);
    b.setUint16(20, 1, true); b.setUint16(22, 1, true); b.setUint32(24, 16000, true);
    b.setUint32(28, 32000, true); b.setUint16(32, 2, true); b.setUint16(34, 16, true);
    w(36, 'data'); b.setUint32(40, n * 2, true);
    let o = 44;
    for (const c of chunks) for (const x of c) { b.setInt16(o, Math.max(-1, Math.min(1, x)) * 32767, true); o += 2; }
    return new Uint8Array(b.buffer);
  },
  async send(chunks, onText) {
    const bytes = WISPR.wav(chunks);
    let bin = ''; for (let i = 0; i < bytes.length; i += 8192) bin += String.fromCharCode(...bytes.subarray(i, i + 8192));
    try {
      const r = await fetch('/api/transcribe', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ audio: btoa(bin) }) });
      const j = await r.json();
      if (j.text) onText(j.text.trim().toLowerCase(), j.detected_language);
    } catch (e) { console.warn('Wispr Flow request failed', e); }
  }
};
