// themes-fx.jsx — ambient motion overlay + corner orb theme switcher

// ─── Ambient motion overlay ───────────────────────────────
// Renders a fixed full-app overlay that swaps based on theme mood.
// Each effect is self-contained CSS animation; some use SVG to emit
// many shapes cheaply.

function FX_Rain() {
  // Diagonal rain streaks on "glass" — for Noir.
  const streaks = React.useMemo(() => {
    const arr = [];
    for (let i = 0; i < 64; i++) {
      arr.push({
        left: Math.random() * 110 - 5,
        len: 24 + Math.random() * 70,
        delay: Math.random() * -4,
        dur: 0.6 + Math.random() * 1.1,
        opacity: 0.06 + Math.random() * 0.18,
      });
    }
    return arr;
  }, []);
  return (
    <div className="fx-rain">
      <div className="fx-rain-glass" />
      {streaks.map((s, i) => (
        <div key={i} className="fx-rain-streak" style={{
          left: `${s.left}%`,
          height: s.len,
          animationDelay: `${s.delay}s`,
          animationDuration: `${s.dur}s`,
          opacity: s.opacity,
        }} />
      ))}
      <div className="fx-rain-drips">
        {Array.from({ length: 14 }).map((_, i) => (
          <div key={i} className="fx-rain-drip" style={{
            left: `${(i * 7.3 + Math.random() * 4) % 100}%`,
            animationDelay: `${-Math.random() * 6}s`,
            animationDuration: `${4 + Math.random() * 4}s`,
          }} />
        ))}
      </div>
    </div>
  );
}

function FX_Snow() {
  const flakes = React.useMemo(() => {
    const arr = [];
    for (let i = 0; i < 42; i++) {
      arr.push({
        left: Math.random() * 100,
        size: 1 + Math.random() * 2.5,
        delay: Math.random() * -16,
        dur: 8 + Math.random() * 14,
        sway: (Math.random() * 30 + 10).toFixed(0),
        opacity: 0.25 + Math.random() * 0.55,
      });
    }
    return arr;
  }, []);
  return (
    <div className="fx-snow">
      {flakes.map((f, i) => (
        <div key={i} className="fx-snow-flake" style={{
          left: `${f.left}%`,
          width: f.size, height: f.size,
          animationDelay: `${f.delay}s`,
          animationDuration: `${f.dur}s`,
          "--sway": `${f.sway}px`,
          opacity: f.opacity,
        }} />
      ))}
    </div>
  );
}

function FX_Stars() {
  const stars = React.useMemo(() => {
    const arr = [];
    for (let i = 0; i < 80; i++) {
      arr.push({
        x: Math.random() * 100,
        y: Math.random() * 100,
        size: Math.random() * 1.6 + 0.4,
        delay: Math.random() * -6,
        dur: 2 + Math.random() * 5,
      });
    }
    return arr;
  }, []);
  return (
    <div className="fx-stars">
      {stars.map((s, i) => (
        <div key={i} className="fx-star" style={{
          left: `${s.x}%`, top: `${s.y}%`,
          width: s.size, height: s.size,
          animationDelay: `${s.delay}s`,
          animationDuration: `${s.dur}s`,
        }} />
      ))}
      <div className="fx-radial-sweep" />
    </div>
  );
}

function FX_Scanlines() {
  // Cyberpunk: drifting scanlines + occasional glitch slice
  return (
    <div className="fx-scan">
      <div className="fx-scan-lines" />
      <div className="fx-scan-glitch" />
      <div className="fx-scan-vignette" />
    </div>
  );
}

// Wuxia ink: slow drifting wash blobs (parchment seams)
function FX_Ink() {
  return (
    <div className="fx-ink">
      <div className="fx-ink-blob a" />
      <div className="fx-ink-blob b" />
      <div className="fx-ink-blob c" />
    </div>
  );
}

// Arcadia glyphs — a few large, faint, slow-drifting glowing background glyphs
const ARCADIA_GLYPHS = [
  // sun + ring
  <svg viewBox="0 0 100 100" fill="none" stroke="currentColor" strokeWidth="1.2">
    <circle cx="50" cy="50" r="14"/><circle cx="50" cy="50" r="28" opacity=".6"/><circle cx="50" cy="50" r="40" opacity=".3"/>
    <path d="M50 4v8M50 88v8M4 50h8M88 50h8M16 16l6 6M78 78l6 6M16 84l6-6M78 22l6-6"/>
  </svg>,
  // hexagram / 6-point
  <svg viewBox="0 0 100 100" fill="none" stroke="currentColor" strokeWidth="1.2">
    <path d="M50 6l38 22v44L50 94 12 72V28z"/>
    <path d="M50 22l24 14v28L50 78 26 64V36z" opacity=".6"/>
    <circle cx="50" cy="50" r="6"/>
  </svg>,
  // sigil / lattice
  <svg viewBox="0 0 100 100" fill="none" stroke="currentColor" strokeWidth="1.2">
    <circle cx="50" cy="50" r="38"/>
    <path d="M50 12v76M12 50h76M22 22l56 56M78 22L22 78"/>
    <circle cx="50" cy="50" r="10" opacity=".7"/>
  </svg>,
  // leaf-circle
  <svg viewBox="0 0 100 100" fill="none" stroke="currentColor" strokeWidth="1.2">
    <circle cx="50" cy="50" r="34"/>
    <path d="M50 16q22 14 0 68M50 16q-22 14 0 68M16 50q14 -22 68 0M16 50q14 22 68 0"/>
  </svg>,
];

function FX_Glyphs() {
  return (
    <div className="fx-glyphs">
      {ARCADIA_GLYPHS.map((g, i) => (
        <div key={i} className={`fx-glyph fx-glyph-${i}`}>{g}</div>
      ))}
      <div className="fx-glyph-mote-set">
        {Array.from({ length: 24 }).map((_, i) => (
          <div key={i} className="fx-glyph-mote" style={{
            left: `${(i * 11 + 5) % 100}%`,
            top: `${(i * 17 + 11) % 100}%`,
            animationDelay: `${-Math.random() * 9}s`,
            animationDuration: `${7 + Math.random() * 7}s`,
          }} />
        ))}
      </div>
    </div>
  );
}

function FX_Shimmer() {
  // Art Deco — slow gold shimmer sweep across the screen
  return (
    <div className="fx-shimmer">
      <div className="fx-shimmer-sweep" />
      <div className="fx-shimmer-rays" />
    </div>
  );
}

function ThemeFX({ themeKey }) {
  const theme = THEMES[themeKey];
  const mood = theme?.mood;
  let inner = null;
  if (mood === "noir")    inner = <FX_Rain />;
  else if (mood === "frost")    inner = <FX_Snow />;
  else if (mood === "holo")     inner = <FX_Stars />;
  else if (mood === "cyber")    inner = <FX_Scanlines />;
  else if (mood === "ink")      inner = <FX_Ink />;
  else if (mood === "arcadia")  inner = <FX_Glyphs />;
  else if (mood === "deco")     inner = <FX_Shimmer />;
  return <div className="theme-fx" data-mood={mood || "none"}>{inner}</div>;
}
window.ThemeFX = ThemeFX;


// ─── Theme switcher orb ────────────────────────────────────
// A circular swatch in the bottom-left of the sidebar.
// On hover, the orb fans out swatches grouped by category.

function ThemeOrb({ themeKey, onPick }) {
  const [open, setOpen] = React.useState(false);
  const hoverTimer = React.useRef(null);

  const enter = () => {
    if (hoverTimer.current) clearTimeout(hoverTimer.current);
    setOpen(true);
  };
  const leave = () => {
    hoverTimer.current = setTimeout(() => setOpen(false), 180);
  };

  const grouped = React.useMemo(() => {
    const out = {};
    THEME_GROUPS.forEach(g => out[g.id] = []);
    THEME_ORDER.forEach(k => {
      const t = THEMES[k];
      if (!t) return;
      (out[t.group] || (out[t.group] = [])).push(k);
    });
    return out;
  }, []);

  const cur = THEMES[themeKey];

  return (
    <div className="theme-orb-host" onMouseEnter={enter} onMouseLeave={leave}>
      <button className={`theme-orb ${open ? "open" : ""}`} aria-label="Switch theme">
        <span className="theme-orb-core" style={{
          background: cur?.tokens["--accent"] || "#fff",
          boxShadow: cur?.tokens["--accent-glow"] || "none",
        }} />
        <span className="theme-orb-ring" />
        <span className="theme-orb-label">{cur?.label}</span>
      </button>

      <div className={`theme-fan ${open ? "open" : ""}`}>
        {THEME_GROUPS.map((grp, gi) => (
          <div key={grp.id} className="theme-fan-group" style={{"--gi": gi}}>
            <div className="theme-fan-group-label">{grp.label}</div>
            <div className="theme-fan-row">
              {(grouped[grp.id] || []).map((k, i) => {
                const t = THEMES[k];
                const isActive = k === themeKey;
                return (
                  <button
                    key={k}
                    className={`theme-swatch ${isActive ? "active" : ""}`}
                    onClick={() => onPick(k)}
                    style={{
                      "--si": i,
                      "--swatch-bg": t.tokens["--accent"],
                      "--swatch-bg-2": t.tokens["--accent-2"],
                      "--swatch-rule": t.tokens["--rule-strong"],
                    }}
                    title={t.label}>
                    <span className="theme-swatch-fill" />
                    <span className="theme-swatch-name">{t.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
window.ThemeOrb = ThemeOrb;
