// soundboard.jsx — QWERTY-laid-out soundboard with categories, key flash, real mic waveform

const QWERTY_ROWS = [
  ["Q","W","E","R","T","Y","U","I","O","P"],
  ["A","S","D","F","G","H","J","K","L"],
  ["Z","X","C","V","B","N","M"],
];

const SB_CATEGORIES = {
  combat:  { hue: 0,   label: "Combat" },
  magic:   { hue: 280, label: "Magic" },
  ambient: { hue: 200, label: "Ambient" },
  social:  { hue: 50,  label: "Social" },
  monster: { hue: 130, label: "Monster" },
  ui:      { hue: 320, label: "UI / Cue" },
};

// Fallback visual bank — provides category colours when no real pad is configured
const SB_BANK = {
  Q: { name: "Quiver Pull",    cat: "combat"  },
  W: { name: "Whirlwind",      cat: "magic"   },
  E: { name: "Eldritch Bolt",  cat: "magic"   },
  R: { name: "Roar",           cat: "monster" },
  T: { name: "Torch Light",    cat: "ambient" },
  Y: { name: "Yelp",           cat: "social"  },
  U: null,
  I: { name: "Inn Crowd",      cat: "social"  },
  O: { name: "Ominous Hum",    cat: "ambient" },
  P: { name: "Page Turn",      cat: "ui"      },

  A: { name: "Arrow Hits",     cat: "combat"  },
  S: { name: "Sword Clash",    cat: "combat"  },
  D: { name: "Dragon Roars",   cat: "monster" },
  F: { name: "Fireball",       cat: "magic"   },
  G: { name: "Goblin Snicker", cat: "monster" },
  H: { name: "Healing Potion", cat: "magic"   },
  J: { name: "Jeer",           cat: "social"  },
  K: { name: "Kettle Drum",    cat: "combat"  },
  L: { name: "Lightning Bolt", cat: "magic"   },

  Z: { name: "Zombie Moan",    cat: "monster" },
  X: { name: "Cross-cut",      cat: "ui"      },
  C: { name: "Cast Spell",     cat: "magic"   },
  V: { name: "Vault Door",     cat: "ambient" },
  B: { name: "Battle Horn",    cat: "combat"  },
  N: null,
  M: { name: "Meadow",         cat: "ambient" },
};

function Soundboard({ themeKey }) {
  const [pressed,    setPressed]    = React.useState(new Set());
  const [listening,  setListening]  = React.useState(true);
  const [hotkeyAlt,  setHotkeyAlt]  = React.useState(false);
  const [lastHeard,  setLastHeard]  = React.useState("");
  const [waveBars,   setWaveBars]   = React.useState(() => Array(28).fill(0.05));
  const [realPads,   setRealPads]   = React.useState({});
  const [keywords,   setKeywords]   = React.useState([]);
  // Modal state: null = closed, or { key, name, file, volume, isNew }
  const [editModal,  setEditModal]  = React.useState(null);

  // Web Audio API refs for real microphone waveform
  const audioCtxRef   = React.useRef(null);
  const analyserRef   = React.useRef(null);
  const micStreamRef  = React.useRef(null);
  // Refs to avoid stale closures in speech recognition handler
  const realPadsRef   = React.useRef(realPads);
  const listeningRef  = React.useRef(listening);
  React.useEffect(() => { realPadsRef.current  = realPads;  }, [realPads]);
  React.useEffect(() => { listeningRef.current = listening; }, [listening]);

  // Fetch real pad config + keyword list on mount
  React.useEffect(() => {
    fetch("/api/soundboard/pads")
      .then(r => r.ok ? r.json() : null)
      .then(data => { if (data) setRealPads(data); })
      .catch(() => {});
    fetch("/api/keywords")
      .then(r => r.ok ? r.json() : null)
      .then(data => { if (data) setKeywords(data); })
      .catch(() => {});
  }, []);

  // Start/stop real microphone for waveform
  React.useEffect(() => {
    if (!listening) {
      if (micStreamRef.current) {
        micStreamRef.current.getTracks().forEach(t => t.stop());
        micStreamRef.current = null;
      }
      if (audioCtxRef.current) {
        audioCtxRef.current.close().catch(() => {});
        audioCtxRef.current = null;
      }
      analyserRef.current = null;
      setWaveBars(Array(28).fill(0.05));
      return;
    }
    navigator.mediaDevices.getUserMedia({ audio: true, video: false })
      .then(stream => {
        micStreamRef.current = stream;
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        audioCtxRef.current = ctx;
        const src      = ctx.createMediaStreamSource(stream);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 128;
        src.connect(analyser);
        analyserRef.current = analyser;
      })
      .catch(() => {});
    return () => {
      if (micStreamRef.current) micStreamRef.current.getTracks().forEach(t => t.stop());
      if (audioCtxRef.current)  audioCtxRef.current.close().catch(() => {});
    };
  }, [listening]);

  // Drive waveform bars from real microphone (or show flat line)
  React.useEffect(() => {
    const id = setInterval(() => {
      const analyser = analyserRef.current;
      if (analyser) {
        const data = new Uint8Array(analyser.frequencyBinCount);
        analyser.getByteFrequencyData(data);
        setWaveBars(Array.from({ length: 28 }, (_, i) => {
          const idx = Math.floor(i * data.length / 28);
          return Math.max(0.04, data[idx] / 255);
        }));
      }
    }, 110);
    return () => clearInterval(id);
  }, []);

  // Web Speech API — keyword → pad trigger
  React.useEffect(() => {
    if (!listening) return;
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) return;

    const recog = new SR();
    recog.continuous     = true;
    recog.interimResults = false;
    recog.lang           = "en-US";

    const tryTrigger = (transcript) => {
      const t = transcript.trim().toLowerCase();
      setLastHeard(t);
      // Real pads first
      for (const [k, pad] of Object.entries(realPadsRef.current)) {
        if (pad?.name && t.includes(pad.name.toLowerCase())) {
          setPressed(p => { const n = new Set(p); n.add(k); return n; });
          setTimeout(() => setPressed(p => { const n = new Set(p); n.delete(k); return n; }), 220);
          fetch("/api/soundboard/trigger", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ key: k, name: pad.name }),
          }).catch(() => {});
          return;
        }
      }
      // Fallback to demo bank
      for (const [k, slot] of Object.entries(SB_BANK)) {
        if (slot?.name && t.includes(slot.name.toLowerCase())) {
          setPressed(p => { const n = new Set(p); n.add(k); return n; });
          setTimeout(() => setPressed(p => { const n = new Set(p); n.delete(k); return n; }), 220);
          fetch("/api/soundboard/trigger", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ key: k, name: slot.name }),
          }).catch(() => {});
          return;
        }
      }
    };

    recog.onresult = (event) => {
      const last = event.results[event.results.length - 1];
      if (last.isFinal) tryTrigger(last[0].transcript);
    };
    recog.onerror = () => {};
    recog.onend   = () => {
      if (listeningRef.current) setTimeout(() => { try { recog.start(); } catch {} }, 250);
    };
    try { recog.start(); } catch {}
    return () => { try { recog.abort(); } catch {} };
  }, [listening]);

  // Physical key press → trigger
  React.useEffect(() => {
    const down = (e) => {
      if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return;
      if (hotkeyAlt) {
        if (!e.altKey) return;
        e.preventDefault();
      } else {
        if (e.ctrlKey || e.metaKey || e.altKey) return;
      }
      const k = e.key.toUpperCase();
      if ((SB_BANK[k] || realPads[k]) && !pressed.has(k)) {
        triggerPad(k);
      }
    };
    window.addEventListener("keydown", down);
    return () => window.removeEventListener("keydown", down);
  }, [hotkeyAlt, pressed, realPads]);

  const triggerPad = (k) => {
    if (!SB_BANK[k] && !realPads[k]) return;
    setPressed(p => { const n = new Set(p); n.add(k); return n; });
    setTimeout(() => setPressed(p => { const n = new Set(p); n.delete(k); return n; }), 220);
    const name = realPads[k]?.name || SB_BANK[k]?.name;
    if (name) {
      fetch("/api/soundboard/trigger", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key: k, name }),
      }).catch(() => {});
    }
  };

  const savePad = (key, name, file, volume) => {
    fetch(`/api/soundboard/pads/${key}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, file, volume }),
    })
      .then(r => r.ok ? r.json() : null)
      .then(d => {
        if (d?.status === "ok") {
          setRealPads(prev => ({ ...prev, [key]: { key, name, file, volume } }));
        }
      })
      .catch(() => {});
    setEditModal(null);
  };

  const deletePad = (key) => {
    fetch(`/api/soundboard/pads/${key}`, { method: "DELETE" }).catch(() => {});
    setRealPads(prev => {
      const next = { ...prev };
      delete next[key];
      return next;
    });
  };

  const openEditModal = (key) => {
    const existing = realPads[key];
    setEditModal({
      key,
      name:   existing?.name   || SB_BANK[key]?.name || key,
      file:   existing?.file   || "",
      volume: existing?.volume ?? 0.5,
      isNew:  !existing,
    });
  };

  const card = (k) => {
    const slot    = SB_BANK[k];
    const real    = realPads[k];
    const cat     = slot ? SB_CATEGORIES[slot.cat] : null;
    const isPressed = pressed.has(k);
    const hasSound  = !!(slot || real);
    const hasFile   = !!(real?.file);
    const displayName = real ? real.name : (slot ? slot.name : "Empty");
    const cls = `sb-card ${hasSound ? "" : "empty"} ${isPressed ? "pressed" : ""}`;
    return (
      <div key={k} className={cls}
        style={{ "--card-hue": cat ? cat.hue : 0 }}
        onClick={() => hasFile ? triggerPad(k) : openEditModal(k)}>
        {cat && <div className="sb-cat-stripe" />}
        <div className="sb-flash" />
        <div className="sb-key">{k}</div>
        <div className="sb-label">{displayName}</div>
        {hasSound && (
          <div className="sb-actions" onClick={e => e.stopPropagation()}>
            <span title="Edit" onClick={() => openEditModal(k)}>✎</span>
            {real && (
              <span title="Remove" onClick={() => deletePad(k)}>✕</span>
            )}
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="content">
      {/* Header */}
      <div className="view-header">
        <CornerOrnament ornament={THEMES[themeKey].ornament} />
        <div style={{ flex: "0 0 auto" }}>
          <div className="scene-label">SOUNDBOARD · 26 SLOTS</div>
          <div className="view-title">Soundboard</div>
          <div className="view-sub">QWERTY-mapped triggers · keyboard, mouse, or speech</div>
        </div>

        <div style={{ flex: 1 }} />

        <div className={`pill-toggle ${listening ? "on listening" : ""}`} onClick={() => setListening(l => !l)}>
          <div className="gt-led" />
          <span>{listening ? "Mic On" : "Mic Off"}</span>
        </div>

        <div className={`pill-toggle ${hotkeyAlt ? "on" : ""}`} onClick={() => setHotkeyAlt(a => !a)}>
          <div className="gt-led" />
          <span>Hotkeys: Alt</span>
        </div>

        <button className="motif-btn" style={{ padding: "8px 14px", fontSize: 11 }}
          onClick={() => setEditModal({ key: "", name: "", file: "", volume: 0.5, isNew: true })}>
          + Add Sample
        </button>
      </div>

      {/* Board */}
      <div className="sb-frame">
        <CornerOrnament ornament={THEMES[themeKey].ornament} />
        <div className="sb-legend">
          {Object.entries(SB_CATEGORIES).map(([k, c]) => (
            <div key={k} className="sb-legend-item">
              <div className="sb-legend-dot" style={{ background: `hsl(${c.hue}, 65%, 55%)` }} />
              <span>{c.label}</span>
            </div>
          ))}
        </div>

        <div className="sb-row r1">{QWERTY_ROWS[0].map(card)}</div>
        <div className="sb-row r2">{QWERTY_ROWS[1].map(card)}</div>
        <div className="sb-row r3">{QWERTY_ROWS[2].map(card)}</div>
      </div>

      {/* Speech / mic bar */}
      <div className="speech-bar">
        <span className="sp-key">{lastHeard ? "Last heard" : "Listening…"}</span>
        {lastHeard && <span className="sp-val">"{lastHeard}"</span>}
        <div className="sp-wave">
          {waveBars.map((h, i) => (
            <div key={i} className="sp-bar" style={{ height: `${listening ? h * 100 : 6}%` }} />
          ))}
        </div>
        <span className="sp-key">{listening ? "Mic active" : "Mic off"}</span>
      </div>

      {/* Pad edit modal */}
      {editModal && (
        <div style={{
          position: "fixed", inset: 0, background: "rgba(0,0,0,.65)",
          display: "flex", alignItems: "center", justifyContent: "center",
          zIndex: 200,
        }} onClick={() => setEditModal(null)}>
          <div style={{
            background: "var(--panel)",
            border: "1px solid var(--rule-strong)",
            borderRadius: "calc(var(--radius) * 1px)",
            padding: 24,
            width: 340,
            display: "flex", flexDirection: "column", gap: 14,
            boxShadow: "0 8px 32px rgba(0,0,0,.7)",
          }} onClick={e => e.stopPropagation()}>
            <div style={{
              fontFamily: "var(--font-display)", letterSpacing: ".14em", textTransform: "uppercase",
              fontSize: 13, color: "var(--accent)", fontWeight: 700,
              textShadow: "var(--accent-glow)",
            }}>
              {editModal.isNew ? "Add Sample" : `Edit · ${editModal.key}`}
            </div>

            {editModal.isNew && (
              <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                <label style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)", textTransform: "uppercase", letterSpacing: ".12em" }}>Key (A – Z)</label>
                <select className="input-field mono"
                  value={editModal.key}
                  onChange={e => setEditModal(prev => ({ ...prev, key: e.target.value }))}>
                  <option value="">— choose —</option>
                  {"QWERTYUIOPASDFGHJKLZXCVBNM".split("").map(k => (
                    <option key={k} value={k}>{k}{realPads[k] ? " (occupied)" : ""}</option>
                  ))}
                </select>
              </div>
            )}

            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <label style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)", textTransform: "uppercase", letterSpacing: ".12em" }}>Name</label>
              <input type="text" className="input-field mono"
                value={editModal.name}
                onChange={e => setEditModal(prev => ({ ...prev, name: e.target.value }))}
                placeholder="Sound name…"
              />
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <label style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)", textTransform: "uppercase", letterSpacing: ".12em" }}>Sound (keyword)</label>
              <select className="input-field mono"
                value={editModal.file}
                onChange={e => {
                  const phrase = e.target.value;
                  setEditModal(prev => ({
                    ...prev,
                    file: phrase,
                    name: (prev.isNew || !prev.name || prev.name === prev.file) ? phrase : prev.name,
                  }));
                }}>
                <option value="">— select keyword —</option>
                {keywords.map(k => (
                  <option key={k.phrase} value={k.phrase}>{k.phrase}</option>
                ))}
              </select>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <div style={{ display: "flex", justifyContent: "space-between", fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)", textTransform: "uppercase", letterSpacing: ".12em" }}>
                <span>Volume</span>
                <span style={{ color: "var(--accent)" }}>{(editModal.volume * 100).toFixed(0)}%</span>
              </div>
              <input type="range" min={0} max={1} step={0.01}
                value={editModal.volume}
                style={{ width: "100%", accentColor: "var(--accent)" }}
                onChange={e => setEditModal(prev => ({ ...prev, volume: parseFloat(e.target.value) }))}
              />
            </div>

            <div style={{ display: "flex", gap: 8, justifyContent: "flex-end", marginTop: 4 }}>
              <button className="btn" onClick={() => setEditModal(null)}>Cancel</button>
              <button className="tport-btn play active"
                style={{ width: "auto", padding: "0 16px", fontSize: 11 }}
                disabled={!editModal.key || !editModal.name}
                onClick={() => savePad(editModal.key, editModal.name, editModal.file, editModal.volume)}>
                Save
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

window.Soundboard = Soundboard;
