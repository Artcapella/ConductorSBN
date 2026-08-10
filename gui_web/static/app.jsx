// app.jsx — main mixer app

const { useState, useEffect, useRef, useMemo } = React;

const SCENES = [
  { id: "forest",   name: "Enchanted Forest",   bpm: 84,  key: "Em" },
  { id: "tavern",   name: "The Crooked Tankard", bpm: 110, key: "G"  },
  { id: "ritual",   name: "Blood Ritual",        bpm: 60,  key: "C#m" },
  { id: "battle",   name: "Drums of War",        bpm: 140, key: "Dm" },
  { id: "city",     name: "Spire of the Arcane", bpm: 96,  key: "Bb" },
];

const NAV = [
  { id: "keywords",   label: "Keywords",         primary: false, group: "INPUT" },
  { id: "soundboard", label: "Soundboard",        primary: true,  group: "INPUT" },
  { id: "gestures",   label: "Gestures",          primary: true,  group: "INPUT" },
  { id: "voicefx",    label: "Voice FX",          primary: false, group: "OUTPUT" },
  { id: "mixer",      label: "Mixer",             primary: true,  group: "OUTPUT" },
  { id: "music",      label: "Background Music",  primary: false, group: "OUTPUT" },
  { id: "discord",    label: "Discord Voice",     primary: false, group: "OUTPUT" },
  { id: "yt",         label: "YT → Stems",        primary: false, group: "TOOLS" },
  { id: "setup",      label: "Setup",             primary: false, group: "TOOLS" },
];

// CSS-vars helper
function applyTheme(themeKey) {
  const th = THEMES[themeKey];
  const root = document.querySelector(".app");
  if (!root) return;
  Object.entries(th.tokens).forEach(([k, v]) => root.style.setProperty(k, v));
  root.style.setProperty("--font-display", th.fontDisplay);
  root.style.setProperty("--font-body", th.fontBody);
  root.style.setProperty("--font-mono", th.fontMono);
  root.style.setProperty("--radius", th.radius);
}

const TWEAK_DEFAULTS = /*EDITMODE-BEGIN*/{
  "theme": "steampunk",
  "density": 1.0,
  "glow": 1.0,
  "texture": 1.0,
  "fontScale": 1.0,
  "radius": -1
}/*EDITMODE-END*/;

function CornerOrnament({ ornament }) {
  if (ornament === "none") return null;
  let path;
  if (ornament === "rivets") path = <svg viewBox="0 0 18 18" fill="currentColor"><circle cx="3" cy="3" r="1.6"/><path d="M3 3 L14 3 M3 3 L3 14" stroke="currentColor" strokeWidth=".7" fill="none" opacity=".6"/></svg>;
  else if (ornament === "runes") path = <svg viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth=".9"><path d="M2 2 L8 2 L2 8 Z M2 12 L2 16 M14 14 L18 14"/></svg>;
  else if (ornament === "leaves") path = <svg viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth=".9"><path d="M2 2 Q9 2 9 9 Q9 16 16 16 M2 2 Q5 5 9 5 M9 9 Q12 9 12 12"/></svg>;
  else if (ornament === "cracks") path = <svg viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth=".7"><path d="M0 5 L5 5 L7 2 L9 6 L14 5 M0 9 L4 11 L7 14"/></svg>;
  else if (ornament === "soft") path = <svg viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth=".9"><path d="M2 9 Q2 2 9 2"/></svg>;
  else if (ornament === "screws") path = <svg viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth=".9"><circle cx="4" cy="4" r="2.5" fill="currentColor" opacity=".4"/><path d="M2.5 4 L5.5 4 M4 2.5 L4 5.5"/></svg>;
  // ── New ornaments ──────────────────────────────────────────
  else if (ornament === "deco") path = <svg viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth=".9"><path d="M0 0 L8 0 L8 2 L6 2 L6 4 L4 4 L4 6 L2 6 L2 8 L0 8 Z" fill="currentColor" opacity=".25"/><path d="M0 0 L8 0 M0 0 L0 8 M2 6 L6 2 M3 5 L5 3"/><circle cx="1" cy="1" r=".7" fill="currentColor"/></svg>;
  else if (ornament === "brush") path = <svg viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round"><path d="M1 3q4-2 7 1q3 3 7 1" opacity=".85"/><path d="M1 7q3-1 5 1" opacity=".55"/></svg>;
  else if (ornament === "emblem") path = <svg viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth=".7"><path d="M2 2 L7 2 L9 4 L7 6 L2 6 Z"/><circle cx="4" cy="4" r="1"/><path d="M2 9 L4 11 M2 13 L6 13"/></svg>;
  else if (ornament === "norse") path = <svg viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1" strokeLinejoin="miter"><path d="M2 2 L2 8 L5 5 L8 8 L8 2 M2 12 L8 12 M3 14 L7 14 M4 16 L6 16"/></svg>;
  else if (ornament === "glyph") path = <svg viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth=".9" strokeLinecap="round"><circle cx="4" cy="4" r="2.5"/><circle cx="4" cy="4" r="3.8" opacity=".5"/><path d="M4 1 L4 1.6 M4 6.4 L4 7 M1 4 L1.6 4 M6.4 4 L7 4"/><path d="M9 9 L13 13 M13 9 L9 13" opacity=".6"/></svg>;
  else if (ornament === "edge") path = <svg viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.2" strokeLinejoin="miter"><path d="M0 0 L6 0 L8 2 L8 4 M0 0 L0 6 L2 8 L4 8"/></svg>;
  else return null;
  return (
    <>
      <span className="corner-orn tl">{path}</span>
      <span className="corner-orn tr">{path}</span>
      <span className="corner-orn bl">{path}</span>
      <span className="corner-orn br">{path}</span>
    </>
  );
}
window.CornerOrnament = CornerOrnament;

// Popout mode: pywebview opens a second native window for a single view.
// Also works in the browser (window.open fallback).
const _popoutParams = new URLSearchParams(location.search);
const IS_POPOUT   = _popoutParams.get("popout") === "1";
const POPOUT_VIEW = _popoutParams.get("view") || "mixer";

function App() {
  const [t, setTweak] = useTweaks(TWEAK_DEFAULTS);
  const themeKey = THEMES[t.theme] ? t.theme : "steampunk";
  const theme = THEMES[themeKey];
  const radius = t.radius >= 0 ? t.radius : theme.radius;

  const [active, setActive] = useState(IS_POPOUT ? POPOUT_VIEW : "mixer");
  const [scene, setScene] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [intensity, setIntensity] = useState(2);
  const [master, setMaster] = useState(0.8);
  const [gestureOn, setGestureOn] = useState(true);

  // real backend state (augments simulated state when available)
  const [mixerAvail, setMixerAvail] = useState(false);
  const masterTimeoutRef = useRef(null);

  // song directory + available songs
  const [stemsDirPath, setStemsDirPath] = useState("");
  const [availableSongs, setAvailableSongs] = useState([]);
  const [currentSongId, setCurrentSongId] = useState("");

  // timeline
  const [timelineRatio, setTimelineRatio] = useState(0);
  const [timelinePos,   setTimelinePos]   = useState(0);
  const [timelineDur,   setTimelineDur]   = useState(0);
  const [isSeeking,     setIsSeeking]     = useState(false);
  const seekingRef = useRef(false);

  // inline song-name editing
  const [editingName,   setEditingName]   = useState(false);
  const [nameInput,     setNameInput]     = useState("");
  const nameSubmittedRef = useRef(false);

  // per-stem state
  const [stemState, setStemState] = useState(() =>
    STEM_DEFS.reduce((acc, s) => {
      acc[s.id] = { vol: s.vol, mute: false, solo: false, level: 0, peak: 0, progress: 0 };
      return acc;
    }, {})
  );

  // which stem IDs the backend currently has loaded (null = demo mode, show all)
  const [liveStems, setLiveStems] = useState(null);

  // simulated gesture-active stem (rotates)
  const [gestureStem, setGestureStem] = useState("bass");

  // beat clock state
  const sc = SCENES[scene];
  const [beat, setBeat] = useState(0); // 0..3
  const [bar, setBar] = useState(1);

  // ── mount: fetch available songs ──
  useEffect(() => {
    fetch("/api/mixer/songs").then(r => r.ok ? r.json() : null).then(d => {
      if (!d) return;
      setStemsDirPath(d.path || "");
      setAvailableSongs(d.songs || []);
    }).catch(() => {});
  }, []);

  // ── mount: fetch real mixer state + open SSE stream ──
  useEffect(() => {
    fetch("/api/mixer/state").then(r => r.ok ? r.json() : null).then(d => {
      if (!d || !d.available) return;
      setMixerAvail(true);
      if (d.playing !== undefined) setPlaying(d.playing);
      setStemState(prev => {
        const next = { ...prev };
        Object.entries(d.stems || {}).forEach(([id, s]) => {
          if (next[id]) next[id] = { ...next[id], vol: s.volume, mute: s.muted };
        });
        return next;
      });
    }).catch(() => {});

    const es = new EventSource("/api/events");
    // SSE "hotkey" events are informational only — the backend already executed
    // the mixer action directly (so it fires even when this window is unfocused).
    // Do not call toggleMute/etc. here; the "mixer" state event will update the UI.
    es.addEventListener("mixer", e => {
      try {
        const d = JSON.parse(e.data);
        if (!d.available) return;
        setMixerAvail(true);
        const stemKeys = Object.keys(d.stems || {});
        if (stemKeys.length) setLiveStems(new Set(stemKeys));
        if (d.playing !== undefined) setPlaying(d.playing);
        setStemState(prev => {
          const next = { ...prev };
          Object.entries(d.stems || {}).forEach(([id, s]) => {
            if (next[id]) {
              next[id] = {
                ...next[id],
                vol:   s.volume,
                mute:  s.muted,
                level: s.level ?? next[id].level,
              };
            } else {
              // Stem from the backend not in STEM_DEFS (e.g. "other") — add it
              next[id] = {
                vol: s.volume ?? 0.5, mute: s.muted ?? false,
                solo: false, level: s.level ?? 0, peak: 0, progress: 0,
              };
            }
          });
          return next;
        });
      } catch {}
    });
    return () => es.close();
  }, []);

  // ── browser-native Ctrl+key hotkeys (browser mode only) ──
  // In PyWebView mode pynput handles all Ctrl+keys globally via SSE, so we
  // skip the in-browser handler to avoid double-firing when the window is focused.
  useEffect(() => {
    const handler = (e) => {
      if (window.pywebview) return;
      if (!e.ctrlKey) return;
      const tag = document.activeElement?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      const k = e.key;
      if (/^[1-9]$/.test(k)) {
        e.preventDefault();
        window.__conductorHotkey && window.__conductorHotkey(k);
      } else if (k === "ArrowUp") {
        e.preventDefault();
        window.__conductorHotkey && window.__conductorHotkey("up");
      } else if (k === "ArrowDown") {
        e.preventDefault();
        window.__conductorHotkey && window.__conductorHotkey("down");
      } else if (k === "ArrowRight") {
        e.preventDefault();
        window.__conductorHotkey && window.__conductorHotkey("right");
      } else if (k === "ArrowLeft") {
        e.preventDefault();
        window.__conductorHotkey && window.__conductorHotkey("left");
      } else if (k === " ") {
        e.preventDefault();
        window.__conductorHotkey && window.__conductorHotkey("space");
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  // keep seekingRef in sync to avoid race in interval
  useEffect(() => { seekingRef.current = isSeeking; }, [isSeeking]);

  // ── timeline position poll ──
  useEffect(() => {
    if (!mixerAvail) return;
    const id = setInterval(() => {
      if (seekingRef.current) return;
      fetch("/api/mixer/position")
        .then(r => r.json())
        .then(d => {
          setTimelineRatio(d.ratio || 0);
          setTimelinePos(d.position || 0);
          setTimelineDur(d.duration || 0);
        })
        .catch(() => {});
    }, 500);
    return () => clearInterval(id);
  }, [mixerAvail]);

  // ── master volume → debounced API call ──
  useEffect(() => {
    if (masterTimeoutRef.current) clearTimeout(masterTimeoutRef.current);
    masterTimeoutRef.current = setTimeout(() => {
      fetch("/api/mixer/master", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({volume: master}),
      }).catch(() => {});
    }, 200);
  }, [master]);

  // ── apply theme tokens to the .app root ──
  useEffect(() => { applyTheme(themeKey); }, [themeKey]);

  // ── tick: beat clock + level animation ──
  useEffect(() => {
    if (!playing) return;
    const ms = 60000 / sc.bpm;
    const id = setInterval(() => {
      setBeat(b => {
        const nb = (b + 1) % 4;
        if (nb === 0) setBar(x => x + 1);
        return nb;
      });
    }, ms);
    return () => clearInterval(id);
  }, [playing, sc.bpm]);

  // simulated audio levels — only when no real backend
  useEffect(() => {
    if (mixerAvail) return;
    const id = setInterval(() => {
      setStemState(prev => {
        const next = { ...prev };
        STEM_DEFS.forEach(s => {
          const cur = next[s.id];
          if (!cur) return;
          const drive = playing ? cur.vol * (Math.random() * 0.6 + 0.4) * (cur.mute ? 0 : 1) : 0;
          const wobble = Math.sin(Date.now() * 0.004 + s.hue) * 0.08;
          const target = Math.max(0, Math.min(1, drive + wobble));
          const newLevel = cur.level * 0.55 + target * 0.45;
          const newPeak = Math.max(cur.peak * 0.92, newLevel);
          const newProg = playing ? (cur.progress + 0.004) % 1 : cur.progress;
          next[s.id] = { ...cur, level: newLevel, peak: newPeak, progress: newProg };
        });
        return next;
      });
    }, 80);
    return () => clearInterval(id);
  }, [playing, mixerAvail]);

  // rotate gesture-active stem every 2.5s (demo only)
  useEffect(() => {
    if (!gestureOn || mixerAvail) return;
    const id = setInterval(() => {
      setGestureStem(prev => {
        const idx = STEM_DEFS.findIndex(s => s.id === prev);
        return STEM_DEFS[(idx + 1) % STEM_DEFS.length].id;
      });
    }, 2500);
    return () => clearInterval(id);
  }, [gestureOn, mixerAvail]);

  // simulate gesture-driven volume changes (demo only)
  useEffect(() => {
    if (!gestureOn || !playing || mixerAvail) return;
    const id = setInterval(() => {
      setStemState(prev => {
        const cur = prev[gestureStem];
        if (!cur) return prev;
        const target = 0.3 + Math.sin(Date.now() * 0.001) * 0.4;
        return { ...prev, [gestureStem]: { ...cur, vol: cur.vol * 0.7 + target * 0.3 } };
      });
    }, 200);
    return () => clearInterval(id);
  }, [gestureStem, gestureOn, playing, mixerAvail]);

  const setVol = (id, v) => {
    setStemState(p => ({ ...p, [id]: { ...p[id], vol: v } }));
    fetch(`/api/mixer/stem/${id}/vol`, {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({volume: v}),
    }).catch(() => {});
  };
  const toggleMute = (id) => {
    setStemState(p => ({ ...p, [id]: { ...p[id], mute: !p[id].mute } }));
    fetch(`/api/mixer/stem/${id}/mute`, {method: "POST"}).catch(() => {});
  };
  const toggleSolo = (id) => {
    setStemState(p => ({ ...p, [id]: { ...p[id], solo: !p[id].solo } }));
    fetch(`/api/mixer/stem/${id}/solo`, {method: "POST"}).catch(() => {});
  };

  const loadSong = (song) => {
    setCurrentSongId(song.id);
    setPlaying(true);
    fetch("/api/mixer/load_path", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({path: song.path, autoplay: true}),
    }).catch(() => {});
  };

  const refreshSongs = (newPath) => {
    const url = newPath
      ? "/api/mixer/songs/dir"
      : "/api/mixer/songs";
    const opts = newPath
      ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({path: newPath})}
      : undefined;
    fetch(url, opts).then(r => r.ok ? r.json() : null).then(d => {
      if (!d) return;
      setStemsDirPath(d.path || "");
      setAvailableSongs(d.songs || []);
    }).catch(() => {});
  };

  const renameSong = (newName) => {
    if (nameSubmittedRef.current || !currentSongId) return;
    nameSubmittedRef.current = true;
    setEditingName(false);
    const trimmed = (newName || "").trim();
    if (!trimmed) return;
    fetch(`/api/mixer/songs/${encodeURIComponent(currentSongId)}/rename`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({name: trimmed}),
    })
      .then(r => r.ok ? r.json() : null)
      .then(d => {
        if (!d || !d.songs) return;
        setAvailableSongs(d.songs);
        if (d.id) setCurrentSongId(d.id);
      })
      .catch(() => {});
  };

  const masterLevel = useMemo(() => {
    const sum = Object.values(stemState).reduce((a, s) => a + s.level * (s.mute ? 0 : 1), 0);
    return Math.min(1, sum / 3 * master);
  }, [stemState, master]);
  const masterPeak = useMemo(() => Math.min(1, masterLevel * 1.1), [masterLevel]);

  // All stems to display: known STEM_DEFS matches first, then any unknown live stems
  const visibleStems = useMemo(() => {
    if (!liveStems) return STEM_DEFS;
    const known = STEM_DEFS.filter(s => liveStems.has(s.id));
    const knownIds = new Set(known.map(s => s.id));
    const extra = [...liveStems]
      .filter(id => !knownIds.has(id))
      .sort()
      .map(id => ({
        id,
        label: id.charAt(0).toUpperCase() + id.slice(1),
        icon: id.charAt(0).toUpperCase(),
        hue: 120,
        vol: 0.5,
        peak: 0.6,
      }));
    return [...known, ...extra];
  }, [liveStems]);

  const navByGroup = useMemo(() => {
    const g = {};
    NAV.forEach(n => { (g[n.group] = g[n.group] || []).push(n); });
    return g;
  }, []);

  const knobRot = ((master - 0.5) * 270);

  const fmtTime = (s) => {
    const sec = Math.floor(s || 0);
    return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`;
  };

  const openPopout = (viewId, label) => {
    if (window.pywebview) {
      window.pywebview.api.open_popout(viewId, label);
    } else {
      window.open(
        `${location.origin}?popout=1&view=${viewId}`,
        "_blank",
        "popup=yes,width=1080,height=720"
      );
    }
  };

  // Global hotkey handler called by HotkeyBackend via pywebview.evaluate_js().
  // Reassigned every render so closures are always fresh.
  window.__conductorHotkey = (keyStr) => {
    if (/^[1-9]$/.test(keyStr)) {
      const idx = parseInt(keyStr, 10) - 1;
      if (visibleStems[idx]) toggleMute(visibleStems[idx].id);
      return;
    }
    if (keyStr === "up")
      setMaster(v => Math.min(1, Math.round((v + 0.05) * 100) / 100));
    if (keyStr === "down")
      setMaster(v => Math.max(0, Math.round((v - 0.05) * 100) / 100));
    if (keyStr === "right")
      setIntensity(v => {
        const n = Math.min(v + 1, 3);
        fetch("/api/mixer/intensity", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({level: n})}).catch(() => {});
        return n;
      });
    if (keyStr === "left")
      setIntensity(v => {
        const n = Math.max(v - 1, 0);
        fetch("/api/mixer/intensity", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({level: n})}).catch(() => {});
        return n;
      });
    if (keyStr === "space") {
      setPlaying(false);
      setStemState(prev => Object.fromEntries(
        Object.entries(prev).map(([k, v]) => [k, {...v, mute: true}])
      ));
      fetch("/api/mixer/panic", {method: "POST"}).catch(() => {});
    }
  };

  const iconSet = Icon[theme.iconSet] || Icon.modern;

  return (
    <div className="app" data-theme={themeKey} data-light={!!theme.light} data-ornament={theme.ornament}
      data-popout={IS_POPOUT}
      style={{
        "--radius": radius,
        "--density": t.density,
        "--glow-mul": t.glow,
        "--tex-mul": t.texture,
        "--font-scale": t.fontScale,
      }}>

      {/* Title bar — hidden in popout windows */}
      {!IS_POPOUT && <div className="titlebar">
        <div className="tb-dot" />
        <div className="tb-title">ConductorSBN</div>
        <div className="tb-sep" />
        <div className="tb-status">{theme.label.toUpperCase()} · {playing ? "LIVE" : "IDLE"} · {sc.bpm} BPM</div>
        <div className="tb-spacer" />
        <div className="tb-win">
          <button>—</button>
          <button>▢</button>
          <button className="tb-close">✕</button>
        </div>
      </div>}

      {/* Ambient motion overlay (per-theme) */}
      <ThemeFX themeKey={themeKey} />

      {/* Sidebar — hidden in popout windows */}
      {!IS_POPOUT && <div className="sidebar">
        <div className="brand">
          <div className="brand-mark">C</div>
          <div>
            <div className="brand-name">Conductor</div>
            <div className="brand-sub">SBN · v2.0</div>
          </div>
        </div>
        {Object.entries(navByGroup).map(([g, items]) => (
          <React.Fragment key={g}>
            <div className="nav-section">{g}</div>
            {items.map(n => (
              <div key={n.id}
                className={`nav-item ${active === n.id ? "active" : ""}`}
                onClick={() => setActive(n.id)}>
                <div className="nav-icon">{iconSet[n.id]}</div>
                <span>{n.label}</span>
                <span className="nav-pop"
                  onClick={e => { e.stopPropagation(); openPopout(n.id, n.label); }}>
                  {PopOut}
                </span>
              </div>
            ))}
          </React.Fragment>
        ))}

        <ThemeOrb themeKey={themeKey} onPick={(k) => setTweak("theme", k)} />
      </div>}

      {/* Content */}
      {active === "soundboard" && <Soundboard themeKey={themeKey} />}
      {active === "gestures" && <Gesture themeKey={themeKey} />}
      {active === "keywords" && <Keywords themeKey={themeKey} />}
      {active === "voicefx" && <VoiceFX themeKey={themeKey} />}
      {active === "music" && <Music themeKey={themeKey} />}
      {active === "yt" && <YT themeKey={themeKey} />}
      {active === "setup" && <Setup themeKey={themeKey} />}
      {active === "discord" && <Discord themeKey={themeKey} />}
      {active === "mixer" && (
      <div className="content">

        {/* Scene bar */}
        <div className="scene-bar">
          <CornerOrnament ornament={theme.ornament} />
          <div style={{flex: "0 0 auto"}}>
            <div className="scene-label">SCENE · {mixerAvail ? (currentSongId || "—") : String(scene + 1).padStart(2, "0")}</div>
            {editingName && mixerAvail && currentSongId ? (
              <input
                className="scene-name"
                style={{
                  background: "transparent", border: "none",
                  outline: "2px solid var(--accent)", borderRadius: "2px",
                  padding: "0 4px", width: "100%", color: "inherit",
                  fontFamily: "inherit", fontWeight: "inherit", letterSpacing: "inherit",
                }}
                value={nameInput}
                autoFocus
                onChange={e => setNameInput(e.target.value)}
                onKeyDown={e => {
                  if (e.key === "Enter") renameSong(nameInput);
                  if (e.key === "Escape") setEditingName(false);
                }}
                onBlur={() => renameSong(nameInput)}
              />
            ) : (
              <div
                className="scene-name"
                title={mixerAvail && currentSongId ? "Click to rename" : undefined}
                style={{cursor: mixerAvail && currentSongId ? "text" : undefined}}
                onClick={() => {
                  if (!mixerAvail || !currentSongId) return;
                  const song = availableSongs.find(s => s.id === currentSongId);
                  nameSubmittedRef.current = false;
                  setNameInput(song?.name || "");
                  setEditingName(true);
                }}
              >
                {mixerAvail ? (availableSongs.find(s => s.id === currentSongId)?.name || sc.name) : sc.name}
              </div>
            )}
            {mixerAvail ? (
              <div style={{display: "flex", alignItems: "center", gap: 4, marginTop: 4}}>
                <select
                  className="input-field mono"
                  value={currentSongId}
                  style={{fontSize: 10, padding: "2px 6px", maxWidth: 180}}
                  onChange={e => {
                    const song = availableSongs.find(s => s.id === e.target.value);
                    if (song) loadSong(song);
                  }}>
                  <option value="">— Select song —</option>
                  {availableSongs.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
                <button
                  className="tport-btn"
                  style={{width: 28, height: 28, fontSize: 13}}
                  title="Change stems folder"
                  onClick={() => {
                    fetch(`/api/browse/folder?start=${encodeURIComponent(stemsDirPath)}`)
                      .then(r => (r.ok && r.status !== 204) ? r.json() : null)
                      .then(d => { if (d?.path) refreshSongs(d.path); })
                      .catch(() => {});
                  }}>
                  📁
                </button>
                {availableSongs.length === 0 && (
                  <span style={{fontFamily: "var(--font-mono)", fontSize: 9, color: "var(--fg-mute)"}}>
                    No songs found
                  </span>
                )}
              </div>
            ) : (
              <div className="scene-meta">stems_output / {sc.id}</div>
            )}
          </div>

          <div className="transport" style={{marginLeft: 20}}>
            <button className={`tport-btn play ${playing ? "active" : ""}`} onClick={() => {
              const next = !playing;
              setPlaying(next);
              fetch(next ? "/api/mixer/start" : "/api/mixer/stop", {method: "POST"}).catch(() => {});
            }}>
              {playing ? "❚❚" : "▶"}
            </button>
            <button className="tport-btn stop" onClick={() => {
              setPlaying(false); setBeat(0); setBar(1);
              fetch("/api/mixer/stop", {method: "POST"}).catch(() => {});
            }}>■</button>
            <button className="tport-btn" onClick={() => {
              const next = (scene + 1) % SCENES.length;
              setScene(next);
              fetch(`/api/mixer/scene/${SCENES[next].id}`, {method: "POST"}).catch(() => {});
            }} title="Next scene">»</button>
          </div>

          <div className="readout">
            <div className="ro-pair"><div className="ro-key">BPM</div><div className="ro-val">{sc.bpm}</div></div>
            <div className="ro-sep" />
            <div className="ro-pair"><div className="ro-key">KEY</div><div className="ro-val">{sc.key}</div></div>
            <div className="ro-sep" />
            <div className="ro-pair"><div className="ro-key">BAR · BEAT</div><div className="ro-val">{bar} · {beat + 1}</div></div>
          </div>

          <div className="beat-clock">
            {[0,1,2,3].map(i => (
              <div key={i} className={`beat-dot ${i === 0 ? "bar1" : ""} ${beat === i && playing ? "on" : ""}`} />
            ))}
          </div>

          <div style={{flex: 1}} />

          <div className={`gesture-toggle ${gestureOn ? "on" : ""}`} onClick={() => setGestureOn(g => !g)}>
            <div className="gt-led" />
            <span>Gesture</span>
          </div>

          <button className="panic-btn" onClick={() => {
            setPlaying(false);
            setStemState(prev => Object.fromEntries(Object.entries(prev).map(([k,v]) => [k, {...v, mute: true}])));
            fetch("/api/mixer/panic", {method: "POST"}).catch(() => {});
          }}>PANIC</button>
        </div>

        {/* Timeline bar */}
        {mixerAvail && (
          <div style={{
            display: "flex", alignItems: "center", gap: 8,
            padding: "5px 14px 6px",
            borderBottom: "1px solid var(--border)",
            background: "var(--surface-1)",
          }}>
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 10,
              color: "var(--fg-mute)", width: 30, textAlign: "right", flexShrink: 0 }}>
              {fmtTime(timelinePos)}
            </span>
            <input
              type="range"
              min="0" max="1000" step="1"
              value={Math.round(timelineRatio * 1000)}
              style={{ flex: 1, accentColor: "var(--accent)", cursor: "pointer", height: 4 }}
              onChange={e => {
                const r = Number(e.target.value) / 1000;
                setTimelineRatio(r);
                setTimelinePos(r * timelineDur);
                setIsSeeking(true);
              }}
              onMouseUp={e => {
                const r = Number(e.target.value) / 1000;
                seekingRef.current = false;
                setIsSeeking(false);
                fetch("/api/mixer/seek", {
                  method: "POST", headers: {"Content-Type": "application/json"},
                  body: JSON.stringify({ratio: r}),
                }).catch(() => {});
              }}
              onTouchEnd={e => {
                const r = Number(e.changedTouches[0]?.target?.value || e.target.value) / 1000;
                seekingRef.current = false;
                setIsSeeking(false);
                fetch("/api/mixer/seek", {
                  method: "POST", headers: {"Content-Type": "application/json"},
                  body: JSON.stringify({ratio: r}),
                }).catch(() => {});
              }}
            />
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 10,
              color: "var(--fg-mute)", width: 30, flexShrink: 0 }}>
              {fmtTime(timelineDur)}
            </span>
          </div>
        )}

        {/* Rack: channel strips + master */}
        <div className="rack">
          <div className="strips-frame">
            <CornerOrnament ornament={theme.ornament} />
            {visibleStems.map(stem => {
              const s = stemState[stem.id];
              if (!s) return null;
              return (
                <ChannelStrip
                  key={stem.id}
                  stem={stem}
                  value={s.vol}
                  muted={s.mute}
                  solo={s.solo}
                  level={s.level}
                  peak={s.peak}
                  progress={s.progress}
                  gestureActive={gestureOn && gestureStem === stem.id}
                  onVol={(v) => setVol(stem.id, v)}
                  onMute={() => toggleMute(stem.id)}
                  onSolo={() => toggleSolo(stem.id)}
                />
              );
            })}
          </div>

          {/* Master */}
          <div className="master">
            <CornerOrnament ornament={theme.ornament} />
            <div className="master-title">Master</div>

            <div className="master-section">
              <div className="master-section-title">Output</div>
              <div className="master-vu">
                <VUMeter level={masterLevel} peak={masterPeak} />
                <VUMeter level={masterLevel * 0.96} peak={masterPeak * 0.96} />
              </div>
            </div>

            <div className="master-section">
              <div className="master-section-title">Volume</div>
              <div className="knob-row">
                <div
                  className="knob"
                  style={{"--knob-rot": `${knobRot}deg`}}
                  onMouseDown={(e) => {
                    const start = e.clientY;
                    const sv = master;
                    const move = (ev) => {
                      const dy = start - ev.clientY;
                      setMaster(Math.max(0, Math.min(1, sv + dy / 200)));
                    };
                    const up = () => { window.removeEventListener("mousemove", move); window.removeEventListener("mouseup", up); };
                    window.addEventListener("mousemove", move);
                    window.addEventListener("mouseup", up);
                  }}
                />
                <div className="strip-val" style={{flex: 1, fontSize: 13, padding: "6px 8px"}}>{(master * 100).toFixed(0)}%</div>
              </div>
            </div>

            <div className="master-section">
              <div className="master-section-title">Intensity</div>
              <div className="intensity">
                {[0,1,2].map(i => (
                  <div key={i} className={`intensity-stop ${intensity > i ? "on" : ""}`} onClick={() => {
                    const lv = i + 1;
                    setIntensity(lv);
                    fetch("/api/mixer/intensity", {
                      method: "POST", headers: {"Content-Type": "application/json"},
                      body: JSON.stringify({level: lv}),
                    }).catch(() => {});
                  }} />
                ))}
              </div>
              <div className="intensity-labels"><span>I</span><span>II</span><span>III</span></div>
            </div>

            <div className="master-section">
              <div className="master-section-title">Motifs</div>
              <div className="motifs">
                <MotifBar themeKey={themeKey} />
              </div>
            </div>
          </div>
        </div>

      </div>
      )}

      <TweaksPanel title="Tweaks">
        <TweakSection label="Theme" />
        <TweakSelect label="Direction" value={t.theme}
          options={THEME_ORDER.map(k => ({ value: k, label: THEMES[k].label }))}
          onChange={(v) => setTweak("theme", v)} />

        <TweakSection label="Layout" />
        <TweakSlider label="Density" value={t.density} min={0.85} max={1.2} step={0.01}
          onChange={(v) => setTweak("density", v)} />
        <TweakSlider label="Font scale" value={t.fontScale} min={0.85} max={1.25} step={0.01}
          onChange={(v) => setTweak("fontScale", v)} />
        <TweakSlider label="Corner radius" value={t.radius < 0 ? theme.radius : t.radius} min={0} max={20} step={1}
          onChange={(v) => setTweak("radius", v)} />

        <TweakSection label="Atmosphere" />
        <TweakSlider label="Glow" value={t.glow} min={0} max={2} step={0.05}
          onChange={(v) => setTweak("glow", v)} />
        <TweakSlider label="Texture" value={t.texture} min={0} max={1.5} step={0.05}
          onChange={(v) => setTweak("texture", v)} />
      </TweaksPanel>
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(<App />);
