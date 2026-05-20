// gesture.jsx — webcam preview + MediaPipe-style skeleton + full configuration panels

const FINGERS = [
  { id: "thumb",  label: "Thumb",  glyph: "👍", landmarkChain: [0, 1, 2, 3, 4],     stem: "piano"  },
  { id: "index",  label: "Index",  glyph: "☝",  landmarkChain: [0, 5, 6, 7, 8],     stem: "bass"   },
  { id: "middle", label: "Middle", glyph: "M",  landmarkChain: [0, 9, 10, 11, 12],  stem: "drums"  },
  { id: "ring",   label: "Ring",   glyph: "R",  landmarkChain: [0, 13, 14, 15, 16], stem: "guitar" },
  { id: "pinky",  label: "Pinky",  glyph: "P",  landmarkChain: [0, 17, 18, 19, 20], stem: "synth"  },
];

const STEM_HUE = STEM_DEFS.reduce((acc, s) => { acc[s.id] = s.hue; return acc; }, {});

const BASE_LANDMARKS = [
  [.50, .92],
  [.40, .82], [.34, .72], [.30, .62], [.28, .54],
  [.42, .60], [.40, .44], [.39, .32], [.38, .22],
  [.50, .58], [.50, .40], [.50, .26], [.50, .14],
  [.58, .60], [.60, .44], [.61, .32], [.62, .22],
  [.66, .64], [.70, .52], [.72, .42], [.74, .34],
];

const GESTURE_NAMES = ["OPEN_PALM", "CLOSED_FIST", "POINT_UP", "VICTORY", "THUMB_UP", "PINCH"];

const AVAILABLE_ACTIONS = [
  { id: "none",           label: "— none —" },
  { id: "panic",          label: "Panic (mute all)" },
  { id: "fade_in",        label: "Fade in music" },
  { id: "fade_out",       label: "Fade out music" },
  { id: "play_pause",     label: "Play / Pause mixer" },
  { id: "next_scene",     label: "Next scene" },
  { id: "intensity_up",   label: "Intensity +" },
  { id: "intensity_down", label: "Intensity −" },
  ...STEM_DEFS.flatMap(s => [
    { id: `stem_up_${s.id}`,   label: `${s.label} volume +` },
    { id: `stem_down_${s.id}`, label: `${s.label} volume −` },
    { id: `stem_mute_${s.id}`, label: `${s.label} mute toggle` },
  ]),
];

const ACTION_HOTKEY_LABELS = {
  volume_up:     "Master Vol +",
  volume_down:   "Master Vol −",
  intensity_up:  "Intensity +",
  intensity_down: "Intensity −",
  panic:         "Panic",
};

// ── Key capture hook ──────────────────────────────────────────────────────────
function useKeyCapture(onKey) {
  const [capturing, setCapturing] = React.useState(false);
  React.useEffect(() => {
    if (!capturing) return;
    const handler = e => {
      if (["Control", "Alt", "Shift", "Meta", "CapsLock"].includes(e.key)) return;
      e.preventDefault();
      if (e.key === "Escape") { setCapturing(false); return; }
      onKey(e.key);
      setCapturing(false);
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [capturing, onKey]);
  return [capturing, () => setCapturing(true)];
}

// ── Hotkey capture button ─────────────────────────────────────────────────────
function HotkeyCapture({ value, onChange, label, style }) {
  const [capturing, startCapture] = useKeyCapture(onChange);
  return (
    <button
      className="btn"
      style={{
        padding: "3px 8px", fontSize: 10, fontFamily: "var(--font-mono)",
        letterSpacing: ".08em", minWidth: 60,
        color: capturing ? "var(--accent)" : value ? "var(--fg-1)" : "var(--fg-mute)",
        borderColor: capturing ? "var(--accent)" : undefined,
        ...style,
      }}
      onClick={startCapture}
      title={`${label} — click then press a key. Escape to clear.`}
    >
      {capturing ? "Press key…" : value ? value : "—"}
    </button>
  );
}

function Gesture({ themeKey }) {
  const [detecting,     setDetecting]    = React.useState(false);
  const [camera,        setCamera]       = React.useState("0");
  const [gesture,       setGesture]      = React.useState("OPEN_PALM");
  const [confidence,    setConfidence]   = React.useState(0.94);
  const [time,          setTime]         = React.useState(0);
  const [holdCtrl,      setHoldCtrl]     = React.useState(true);
  const [holdAlt,       setHoldAlt]      = React.useState(false);
  const [activeFinger,  setActiveFinger] = React.useState("index");
  const [gestureAvail,  setGestureAvail] = React.useState(false);
  const [bindingsOpen,  setBindingsOpen] = React.useState(false);
  // real landmark positions [[x,y], ...] from backend SSE (null = use animated demo)
  const [realLandmarks, setRealLandmarks] = React.useState(null);
  // true briefly after a gesture fires, drives the glow flash
  const [gestureFlash,  setGestureFlash] = React.useState(false);
  const flashTimerRef = React.useRef(null);

  // Config persisted via API
  const [cfg, setCfg] = React.useState({
    cooldown: 1.0, sensitivity: 1.0, deadzone: 3,
    finger_stems: FINGERS.reduce((acc, f) => { acc[f.id] = f.stem; return acc; }, {}),
    finger_hotkeys: FINGERS.reduce((acc, f) => { acc[f.id] = ""; return acc; }, {}),
    pause_hotkey: "",
    action_hotkeys: { volume_up: "", volume_down: "", intensity_up: "", intensity_down: "", panic: "" },
    gesture_bindings: {},
  });
  const cfgSaveRef = React.useRef(null);
  const cfgRef     = React.useRef(cfg);
  React.useEffect(() => { cfgRef.current = cfg; }, [cfg]);

  // ── Mount ──
  React.useEffect(() => {
    fetch("/api/gestures/state")
      .then(r => r.ok ? r.json() : null)
      .then(d => {
        if (!d) return;
        setGestureAvail(d.available);
        setDetecting(d.running);
        if (d.last_gesture) setGesture(d.last_gesture);
      })
      .catch(() => {});

    fetch("/api/gestures/config")
      .then(r => r.ok ? r.json() : null)
      .then(d => { if (d) setCfg(d); })
      .catch(() => {});

    const es = new EventSource("/api/events");
    es.addEventListener("gesture", e => {
      try {
        const d = JSON.parse(e.data);
        setGestureAvail(d.available);
        setDetecting(d.running);
        // Update skeleton with real landmark positions (10 Hz)
        if (d.landmarks && d.landmarks.length === 21) {
          setRealLandmarks(d.landmarks);
        } else if (!d.running) {
          setRealLandmarks(null);
        }
      } catch {}
    });
    es.addEventListener("gesture_event", e => {
      try {
        const d = JSON.parse(e.data);
        if (d.gesture) {
          setGesture(d.gesture);
          setConfidence(d.confidence != null ? d.confidence : 0.9);
          setGestureFlash(true);
          if (flashTimerRef.current) clearTimeout(flashTimerRef.current);
          flashTimerRef.current = setTimeout(() => setGestureFlash(false), 800);
          // Dispatch the action bound to this gesture (or fall back to d.action)
          const curCfg = cfgRef.current;
          const action = curCfg.gesture_bindings?.[d.gesture] || d.action;
          if (action && action !== "none") {
            dispatchAction(action);
            // Highlight the finger whose assigned stem this action targets
            if (action.startsWith("stem_")) {
              const stemId = action.split("_").slice(2).join("_");
              const match  = Object.entries(curCfg.finger_stems || {})
                .find(([, s]) => s === stemId);
              if (match) setActiveFinger(match[0]);
            }
          }
        }
      } catch {}
    });
    return () => es.close();
  }, []);

  // ── Debounced config save ──
  const patchCfg = (patch) => {
    setCfg(prev => {
      const next = deepMerge(prev, patch);
      if (cfgSaveRef.current) clearTimeout(cfgSaveRef.current);
      cfgSaveRef.current = setTimeout(() => {
        fetch("/api/gestures/config", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(patch),
        }).catch(() => {});
      }, 400);
      return next;
    });
  };

  function deepMerge(base, patch) {
    const out = { ...base };
    for (const [k, v] of Object.entries(patch)) {
      if (v && typeof v === "object" && !Array.isArray(v) && typeof out[k] === "object") {
        out[k] = { ...out[k], ...v };
      } else {
        out[k] = v;
      }
    }
    return out;
  }

  // ── Animation ──
  React.useEffect(() => {
    if (!detecting) return;
    const id = setInterval(() => setTime(t => t + 0.1), 50);
    return () => clearInterval(id);
  }, [detecting]);

  // Demo gesture cycling — only when backend NOT available
  React.useEffect(() => {
    if (!detecting || gestureAvail) return;
    let i = 0;
    const id = setInterval(() => {
      i++;
      const gName = GESTURE_NAMES[i % GESTURE_NAMES.length];
      setGesture(gName);
      setConfidence(0.78 + Math.random() * 0.2);
      setActiveFinger(FINGERS[i % FINGERS.length].id);
      setGestureFlash(true);
      if (flashTimerRef.current) clearTimeout(flashTimerRef.current);
      flashTimerRef.current = setTimeout(() => setGestureFlash(false), 600);
    }, 2200);
    return () => clearInterval(id);
  }, [detecting, gestureAvail]);

  // ── Hotkey dispatcher ──
  React.useEffect(() => {
    const handler = e => {
      if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return;
      if (!e.ctrlKey) return;
      const k = e.key;
      // Check action hotkeys
      for (const [action, hk] of Object.entries(cfg.action_hotkeys)) {
        if (hk && k === hk) {
          e.preventDefault();
          dispatchAction(action);
          return;
        }
      }
      // Check pause
      if (cfg.pause_hotkey && k === cfg.pause_hotkey) {
        e.preventDefault();
        fetch("/api/mixer/start", { method: "POST" }).catch(() => {}); // toggle
        return;
      }
      // Check finger hotkeys → mute stem
      for (const [finger, hk] of Object.entries(cfg.finger_hotkeys)) {
        if (hk && k === hk) {
          e.preventDefault();
          const stemId = cfg.finger_stems[finger];
          if (stemId) fetch(`/api/mixer/stem/${stemId}/mute`, { method: "POST" }).catch(() => {});
          return;
        }
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [cfg]);

  function dispatchAction(action) {
    const J = (body) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (action === "panic")          fetch("/api/mixer/panic",     { method: "POST" }).catch(() => {});
    if (action === "play_pause")     fetch("/api/mixer/start",     { method: "POST" }).catch(() => {});
    if (action === "fade_in")        fetch("/api/mixer/start",     { method: "POST" }).catch(() => {});
    if (action === "fade_out")       fetch("/api/mixer/stop",      { method: "POST" }).catch(() => {});
    if (action === "next_scene")     fetch("/api/mixer/scene/next",{ method: "POST" }).catch(() => {});
    if (action === "intensity_up")   fetch("/api/mixer/intensity", J({ level: 3 })).catch(() => {});
    if (action === "intensity_down") fetch("/api/mixer/intensity", J({ level: 0 })).catch(() => {});
    if (action.startsWith("stem_")) {
      const parts = action.split("_");
      const op  = parts[1];
      const sid = parts.slice(2).join("_");
      if (op === "mute") fetch(`/api/mixer/stem/${sid}/mute`,  { method: "POST" }).catch(() => {});
      if (op === "up")   fetch(`/api/mixer/stem/${sid}/nudge`, J({ delta:  0.1 })).catch(() => {});
      if (op === "down") fetch(`/api/mixer/stem/${sid}/nudge`, J({ delta: -0.1 })).catch(() => {});
    }
  }

  const landmarks = React.useMemo(() => {
    // Use real MediaPipe landmarks from backend when available
    if (realLandmarks && realLandmarks.length === 21) {
      return realLandmarks.map(([x, y]) => [x, y]);
    }
    // Animated demo fallback
    const sway    = Math.sin(time * 0.6) * 0.012;
    const breathe = Math.sin(time * 0.3) * 0.008;
    return BASE_LANDMARKS.map(([x, y], i) => {
      const isTip = [4, 8, 12, 16, 20].includes(i);
      const k = isTip ? 1.6 : 0.6;
      return [x + sway * k, y + breathe * k];
    });
  }, [time, realLandmarks]);

  const toXY = ([x, y]) => [x * 100, y * 100];
  const connections = FINGERS.flatMap(f => {
    const out = [];
    for (let i = 0; i < f.landmarkChain.length - 1; i++) out.push([f.landmarkChain[i], f.landmarkChain[i + 1], f]);
    return out;
  });
  const palmEdges = [[5, 9], [9, 13], [13, 17], [0, 17]];

  const assignments = cfg.finger_stems;

  return (
    <div className="content">
      <div className="view-header">
        <CornerOrnament ornament={THEMES[themeKey].ornament} />
        <div style={{ flex: "0 0 auto" }}>
          <div className="scene-label">VISION · MEDIAPIPE</div>
          <div className="view-title">Gesture Control</div>
          <div className="view-sub">
            {!gestureAvail ? "mediapipe / cv2 not installed" : detecting ? "30 fps · 21 landmarks" : "Detection paused"}
          </div>
        </div>
        <div style={{ flex: 1 }} />
        <div className="readout">
          <div className="ro-pair"><div className="ro-key">FPS</div><div className="ro-val">{detecting ? 30 : 0}</div></div>
          <div className="ro-sep" />
          <div className="ro-pair"><div className="ro-key">LATENCY</div><div className="ro-val">12ms</div></div>
        </div>
        <button className={`tport-btn play ${detecting ? "active" : ""}`} onClick={() => {
          const next = !detecting;
          setDetecting(next);
          fetch(next ? "/api/gestures/start" : "/api/gestures/stop", { method: "POST" }).catch(() => {});
        }} style={{ width: "auto", padding: "0 16px" }}>
          {detecting ? "❚❚ STOP" : "▶ START"}
        </button>
      </div>

      <div className="gesture-grid">
        {/* ── Camera stage ── */}
        <div className="cam-frame">
          <div className="cam-stage" style={{
            boxShadow: gestureFlash
              ? `0 0 0 2px var(--accent), 0 0 28px 6px color-mix(in srgb, var(--accent) 55%, transparent)`
              : undefined,
            transition: "box-shadow .25s ease-out",
          }}>
            {/* Live MJPEG feed from backend when gesture detection is running */}
            {gestureAvail && detecting && (
              <img
                src="/api/gestures/stream"
                alt=""
                style={{
                  position: "absolute", inset: 0, width: "100%", height: "100%",
                  objectFit: "fill",
                  opacity: 0.85,
                }}
              />
            )}
            <div className="cam-corner tl" /><div className="cam-corner tr" />
            <div className="cam-corner bl" /><div className="cam-corner br" />
            <div className="cam-grid-lines" style={{opacity: gestureAvail && detecting ? 0.25 : 1}} />
            <div className="cam-overlay-info">
              <div className="rec-dot" />
              <span>{detecting ? (gestureAvail ? "REC · LIVE" : "DEMO · 1280×720") : "PAUSED"}</span>
            </div>
            <div className="cam-overlay-info" style={{ top: "auto", bottom: 14, left: 14 }}>
              <span style={{ color: "var(--good)" }}>
                {realLandmarks ? "HAND TRACKED" : "HAND DETECTED"}
              </span>
              <span style={{ color: "var(--fg-mute)" }}>·</span>
              <span>{gesture}</span>
            </div>

            <svg viewBox="0 0 100 100" preserveAspectRatio="none" style={{ position: "absolute", inset: 0 }}>
              <defs>
                {FINGERS.map(f => {
                  const hue = STEM_HUE[assignments[f.id]] ?? 200;
                  return (
                    <radialGradient id={`halo-${f.id}`} key={f.id} cx="50%" cy="50%" r="50%">
                      <stop offset="0%" stopColor={`hsla(${hue}, 90%, 65%, 0.85)`} />
                      <stop offset="50%" stopColor={`hsla(${hue}, 80%, 55%, 0.4)`} />
                      <stop offset="100%" stopColor={`hsla(${hue}, 80%, 55%, 0)`} />
                    </radialGradient>
                  );
                })}
              </defs>
              {FINGERS.map(f => {
                const tipIdx = f.landmarkChain[f.landmarkChain.length - 1];
                const [x, y] = toXY(landmarks[tipIdx]);
                const hue = STEM_HUE[assignments[f.id]] ?? 200;
                const isActive = activeFinger === f.id && detecting;
                const r = isActive ? 14 : 7;
                return (
                  <g key={f.id}>
                    <circle cx={x} cy={y} r={r} fill={`url(#halo-${f.id})`} opacity={isActive ? 1 : .6} style={{ transition: "r .3s, opacity .3s" }} />
                    <circle cx={x} cy={y} r={isActive ? 2 : 1.4} fill={`hsl(${hue}, 90%, 70%)`} stroke="#fff" strokeWidth=".3" />
                  </g>
                );
              })}
              {connections.map(([a, b, f], i) => {
                const [x1, y1] = toXY(landmarks[a]);
                const [x2, y2] = toXY(landmarks[b]);
                const hue = STEM_HUE[assignments[f.id]] ?? 200;
                const isActive = activeFinger === f.id && detecting;
                return (
                  <line key={i} x1={x1} y1={y1} x2={x2} y2={y2}
                    stroke={isActive ? `hsl(${hue}, 90%, 65%)` : "rgba(255,255,255,.55)"}
                    strokeWidth={isActive ? 0.8 : 0.5} strokeLinecap="round"
                    style={{ filter: isActive ? `drop-shadow(0 0 1.5px hsl(${hue}, 90%, 65%))` : "none" }} />
                );
              })}
              {palmEdges.map(([a, b], i) => {
                const [x1, y1] = toXY(landmarks[a]);
                const [x2, y2] = toXY(landmarks[b]);
                return <line key={`p${i}`} x1={x1} y1={y1} x2={x2} y2={y2} stroke="rgba(255,255,255,.35)" strokeWidth=".4" />;
              })}
              {landmarks.map(([x, y], i) => (
                <circle key={i} cx={x * 100} cy={y * 100} r={[0, 5, 9, 13, 17].includes(i) ? .9 : .6} fill="#fff" opacity=".85" />
              ))}
            </svg>
          </div>

          <div className="gesture-readout">
            <div className="gr-section">
              <div className="gr-key">Gesture</div>
              <div className="gr-val">{gesture}</div>
            </div>
            <div className="gr-section" style={{ flex: 1, borderRight: 0 }}>
              <div className="gr-key">Confidence · {(confidence * 100).toFixed(0)}%</div>
              <div className="gr-conf">
                <div className="gr-conf-fill" style={{ width: `${confidence * 100}%` }} />
              </div>
            </div>
          </div>
        </div>

        {/* ── Sidebar ── */}
        <div className="gesture-side" style={{ overflowY: "auto" }}>

          {/* Source */}
          <div className="gs-panel">
            <div className="gs-title">Source</div>
            <div className="gs-row">
              <label>Camera</label>
              <select value={camera} onChange={e => setCamera(e.target.value)}>
                {["0", "1", "2", "3"].map(n => <option key={n} value={n}>Camera {n}</option>)}
              </select>
            </div>
            <div className="gs-row">
              <label>Resolution</label>
              <select defaultValue="1280×720">
                <option>640×480</option>
                <option>1280×720</option>
                <option>1920×1080</option>
              </select>
            </div>
          </div>

          {/* Hold to Activate */}
          <div className="gs-panel">
            <div className="gs-title">Hold to Activate</div>
            <div className={`ptd ${holdCtrl ? "held" : ""}`} onClick={() => setHoldCtrl(v => !v)}>
              <span className="ptd-key">L-CTRL</span>
              <span>Gestures</span>
              <div className="gt-led" />
            </div>
            <div className={`ptd ${holdAlt ? "held" : ""}`} onClick={() => setHoldAlt(v => !v)}>
              <span className="ptd-key">L-ALT</span>
              <span>Speech</span>
              <div className="gt-led" />
            </div>
          </div>

          {/* Finger → Stem */}
          <div className="gs-panel">
            <div className="gs-title">Finger → Stem</div>
            {FINGERS.map(f => {
              const stemId = assignments[f.id] || f.stem;
              const stem   = STEM_DEFS.find(s => s.id === stemId);
              const hue    = stem ? stem.hue : 200;
              const isActive = activeFinger === f.id && detecting;
              return (
                <div key={f.id} className="finger-row">
                  <div className={`finger-glyph ${isActive ? "active" : ""}`} style={{ "--ftc": `hsl(${hue}, 80%, 60%)` }}>
                    {f.glyph}
                  </div>
                  <div className="finger-name">{f.label}</div>
                  <select
                    className="finger-stem"
                    style={{ "--ftc-h": hue }}
                    value={stemId}
                    onChange={e => patchCfg({ finger_stems: { ...cfg.finger_stems, [f.id]: e.target.value } })}
                  >
                    {STEM_DEFS.map(s => <option key={s.id} value={s.id}>{s.label}</option>)}
                  </select>
                </div>
              );
            })}
          </div>

          {/* Tuning */}
          <div className="gs-panel">
            <div className="gs-title">Tuning</div>
            {[
              { key: "cooldown",    label: "Cooldown",    min: 0.5, max: 3.0, step: 0.1, unit: "s",  fmt: v => v.toFixed(1) },
              { key: "sensitivity", label: "Sensitivity", min: 0.1, max: 2.0, step: 0.05, unit: "",  fmt: v => v.toFixed(2) },
              { key: "deadzone",    label: "Deadzone",    min: 1,   max: 10,  step: 1, unit: "°",    fmt: v => v.toFixed(0) },
            ].map(s => (
              <div key={s.key} style={{ marginBottom: 8 }}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 2 }}>
                  <span style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)",
                    letterSpacing: ".1em", textTransform: "uppercase" }}>{s.label}</span>
                  <span style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--accent)" }}>
                    {s.fmt(cfg[s.key] ?? s.min)}{s.unit}
                  </span>
                </div>
                <input
                  type="range" min={s.min} max={s.max} step={s.step}
                  value={cfg[s.key] ?? s.min}
                  onChange={e => patchCfg({ [s.key]: parseFloat(e.target.value) })}
                  style={{ width: "100%", accentColor: "var(--accent)" }}
                />
              </div>
            ))}
          </div>

          {/* Hotkeys */}
          <div className="gs-panel">
            <div className="gs-title">Hotkeys <span style={{ fontFamily: "var(--font-mono)", fontSize: 9, color: "var(--fg-mute)", fontWeight: 400 }}>(Ctrl+key)</span></div>

            {/* Finger stem hotkeys */}
            {FINGERS.map(f => {
              const stemId = cfg.finger_stems?.[f.id] || f.stem;
              return (
                <div key={f.id} style={{ display: "flex", alignItems: "center", gap: 6,
                  fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-2)",
                  marginBottom: 5, letterSpacing: ".06em" }}>
                  <span style={{ flex: 1 }}>{f.glyph} {f.label} ({stemId})</span>
                  <span style={{ color: "var(--fg-mute)" }}>Ctrl+</span>
                  <HotkeyCapture
                    value={cfg.finger_hotkeys?.[f.id] || ""}
                    onChange={k => patchCfg({ finger_hotkeys: { ...cfg.finger_hotkeys, [f.id]: k } })}
                    label={`${f.label} stem mute`}
                  />
                </div>
              );
            })}

            {/* Pause hotkey */}
            <div style={{ display: "flex", alignItems: "center", gap: 6,
              fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-2)",
              marginBottom: 5, letterSpacing: ".06em", marginTop: 6,
              borderTop: "1px solid var(--border)", paddingTop: 6 }}>
              <span style={{ flex: 1 }}>Pause / Resume</span>
              <span style={{ color: "var(--fg-mute)" }}>Ctrl+</span>
              <HotkeyCapture
                value={cfg.pause_hotkey || ""}
                onChange={k => patchCfg({ pause_hotkey: k })}
                label="Pause/Resume mixer"
              />
            </div>

            {/* Mixer action hotkeys */}
            {Object.entries(ACTION_HOTKEY_LABELS).map(([action, label]) => (
              <div key={action} style={{ display: "flex", alignItems: "center", gap: 6,
                fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-2)",
                marginBottom: 5, letterSpacing: ".06em" }}>
                <span style={{ flex: 1 }}>{label}</span>
                <span style={{ color: "var(--fg-mute)" }}>Ctrl+</span>
                <HotkeyCapture
                  value={cfg.action_hotkeys?.[action] || ""}
                  onChange={k => patchCfg({ action_hotkeys: { ...cfg.action_hotkeys, [action]: k } })}
                  label={label}
                />
              </div>
            ))}
          </div>

          {/* Gesture Bindings (collapsible) */}
          <div className="gs-panel">
            <button
              style={{
                width: "100%", background: "var(--surface-2)", border: "1px solid var(--border)",
                borderRadius: "calc(var(--radius) * 1px)", padding: "6px 10px",
                fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-2)",
                letterSpacing: ".1em", textTransform: "uppercase", textAlign: "left",
                cursor: "pointer", display: "flex", justifyContent: "space-between",
              }}
              onClick={() => setBindingsOpen(o => !o)}
            >
              <span>{bindingsOpen ? "▼" : "▶"} Gesture Bindings</span>
            </button>

            {bindingsOpen && (
              <div style={{ marginTop: 8, display: "flex", flexDirection: "column", gap: 6 }}>
                {GESTURE_NAMES.map(gName => {
                  const current = cfg.gesture_bindings?.[gName] || "none";
                  return (
                    <div key={gName} style={{ display: "flex", alignItems: "center", gap: 6 }}>
                      <span style={{ fontFamily: "var(--font-mono)", fontSize: 9, color: "var(--fg-mute)",
                        letterSpacing: ".08em", width: 90, flexShrink: 0 }}>{gName}</span>
                      <select
                        value={current}
                        onChange={e => patchCfg({ gesture_bindings: { ...cfg.gesture_bindings, [gName]: e.target.value } })}
                        style={{ flex: 1, fontFamily: "var(--font-mono)", fontSize: 10,
                          background: "var(--surface-2)", border: "1px solid var(--border)",
                          borderRadius: "calc(var(--radius) * 1px)", color: "var(--fg-1)",
                          padding: "3px 5px" }}
                      >
                        {AVAILABLE_ACTIONS.map(a => (
                          <option key={a.id} value={a.id}>{a.label}</option>
                        ))}
                      </select>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

        </div>
      </div>
    </div>
  );
}

window.Gesture = Gesture;
