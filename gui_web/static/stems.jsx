// stems.jsx — generates pseudorandom but deterministic waveform paths for stems.

const STEM_DEFS = [
  { id: "bass",   label: "Bass",    icon: "B", hue: 28,  vol: 0.62, peak: 0.7  },
  { id: "drums",  label: "Drums",   icon: "D", hue: 0,   vol: 0.78, peak: 0.85 },
  { id: "guitar", label: "Guitar",  icon: "G", hue: 290, vol: 0.45, peak: 0.55 },
  { id: "piano",  label: "Piano",   icon: "P", hue: 200, vol: 0.55, peak: 0.62 },
  { id: "synth",  label: "Synth",   icon: "S", hue: 160, vol: 0.30, peak: 0.4  },
  { id: "vocals", label: "Vocals",  icon: "V", hue: 50,  vol: 0.0,  peak: 0.3  },
];

// deterministic pseudo-random
function rng(seed) {
  let s = seed | 0;
  return () => {
    s = (s * 9301 + 49297) % 233280;
    return s / 233280;
  };
}

function waveformPath(seed, w, h, samples = 80) {
  const r = rng(seed);
  const mid = h / 2;
  const pts = [];
  for (let i = 0; i < samples; i++) {
    const x = (i / (samples - 1)) * w;
    const env = Math.sin((i / samples) * Math.PI) * 0.7 + 0.3;
    const a = (r() * 0.6 + r() * 0.4) * env * (h * 0.46);
    pts.push([x, mid - a, mid + a]);
  }
  let top = `M ${pts[0][0]} ${pts[0][1]}`;
  for (let i = 1; i < pts.length; i++) top += ` L ${pts[i][0]} ${pts[i][1]}`;
  for (let i = pts.length - 1; i >= 0; i--) top += ` L ${pts[i][0]} ${pts[i][2]}`;
  return top + " Z";
}

window.STEM_DEFS = STEM_DEFS;
window.waveformPath = waveformPath;
