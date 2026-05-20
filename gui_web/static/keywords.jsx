// keywords.jsx — keyword library + editor

const KW_CATS = {
  combat:  { hue: 0,   label: "Combat" },
  magic:   { hue: 280, label: "Magic" },
  ambient: { hue: 200, label: "Ambient" },
  social:  { hue: 50,  label: "Social" },
  monster: { hue: 130, label: "Monster" },
  ui:      { hue: 320, label: "UI" },
};

const KEYWORDS = [
  { phrase: "arrow hits",      file: "arrow-hits.mp3",      vol: 0.7, cat: "combat" },
  { phrase: "axe swing",       file: "axe-swing.wav",       vol: 0.6, cat: "combat" },
  { phrase: "battle horn",     file: "battle-horn.mp3",     vol: 0.8, cat: "combat" },
  { phrase: "blade parry",     file: "blade-parry.wav",     vol: 0.55, cat: "combat" },
  { phrase: "cast a spell",    file: "cast-spell.mp3",      vol: 0.6, cat: "magic" },
  { phrase: "crossbow shot",   file: "crossbow-shot.wav",   vol: 0.7, cat: "combat" },
  { phrase: "dragon roars",    file: "dragon-roar.mp3",     vol: 0.85, cat: "monster" },
  { phrase: "eldritch whisper", file: "eldritch.mp3",       vol: 0.5, cat: "magic" },
  { phrase: "fireball",        file: "fireball.mp3",        vol: 0.8, cat: "magic" },
  { phrase: "footsteps",       file: "footsteps.wav",       vol: 0.4, cat: "ambient" },
  { phrase: "goblin snicker",  file: "goblin.wav",          vol: 0.55, cat: "monster" },
  { phrase: "healing potion",  file: "potion.mp3",          vol: 0.6, cat: "magic" },
  { phrase: "horse gallop",    file: "horse-gallop.wav",    vol: 0.65, cat: "ambient" },
  { phrase: "inn crowd",       file: "inn-crowd.mp3",       vol: 0.5, cat: "social" },
  { phrase: "lightning bolt",  file: "lightning.mp3",       vol: 0.85, cat: "magic" },
  { phrase: "ogre stomp",      file: "ogre-stomp.wav",      vol: 0.7, cat: "monster" },
  { phrase: "page turn",       file: "page-turn.wav",       vol: 0.45, cat: "ui" },
  { phrase: "rusted door",     file: "rusted-door.mp3",     vol: 0.5, cat: "ambient" },
  { phrase: "sword clash",     file: "sword-clash.mp3",     vol: 0.6, cat: "combat" },
  { phrase: "tavern laughter", file: "tavern.mp3",          vol: 0.55, cat: "social" },
  { phrase: "thunderclap",     file: "thunder.mp3",         vol: 0.9, cat: "ambient" },
  { phrase: "torchlight crackle", file: "torch.wav",        vol: 0.4, cat: "ambient" },
  { phrase: "wolf howl",       file: "wolf-howl.mp3",       vol: 0.7, cat: "monster" },
  { phrase: "zombie moan",     file: "zombie.mp3",          vol: 0.6, cat: "monster" },
];

function HSlider({ value, onChange, format }) {
  const ref = React.useRef(null);
  const [drag, setDrag] = React.useState(false);
  const handle = (e) => {
    const r = ref.current.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width;
    onChange(Math.max(0, Math.min(1, x)));
  };
  React.useEffect(() => {
    if (!drag) return;
    const move = (e) => handle(e);
    const up = () => setDrag(false);
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
    return () => { window.removeEventListener("mousemove", move); window.removeEventListener("mouseup", up); };
  }, [drag]);
  return (
    <div className="h-slider" ref={ref}
      onMouseDown={(e) => { setDrag(true); handle(e); }}>
      <div className="h-track" />
      <div className="h-fill" style={{width: `${value * 100}%`}} />
      <div className="h-thumb" style={{left: `${value * 100}%`}} />
    </div>
  );
}
window.HSlider = HSlider;

function Keywords({ themeKey }) {
  const [q, setQ] = React.useState("");
  const [filter, setFilter] = React.useState("all");
  const [kws, setKws] = React.useState(KEYWORDS);
  const [selIdx, setSelIdx] = React.useState(18);
  const [draft, setDraft] = React.useState(KEYWORDS[18]);
  const [previewing, setPreviewing] = React.useState(false);

  // Fetch real keywords from sound_config.yaml on mount
  React.useEffect(() => {
    fetch("/api/keywords")
      .then(r => r.ok ? r.json() : null)
      .then(data => {
        if (data && data.length > 0) {
          const normalized = data.map(k => ({...k, cat: k.cat || "combat", vol: k.volume ?? k.vol ?? 0.5}));
          setKws(normalized);
          setSelIdx(0);
          setDraft(normalized[0]);
        }
      })
      .catch(() => {});
  }, []);

  const filtered = React.useMemo(() => {
    return kws
      .map((k, i) => ({ ...k, i }))
      .filter(k => (filter === "all" || k.cat === filter) && k.phrase.toLowerCase().includes(q.toLowerCase()));
  }, [q, filter, kws]);

  const select = (i) => { setSelIdx(i); setDraft(kws[i]); };

  const saveChanges = () => {
    fetch(`/api/keywords/${encodeURIComponent(kws[selIdx]?.phrase || draft.phrase)}`, {
      method: "PUT",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({file: draft.file, volume: draft.vol}),
    })
      .then(r => r.ok ? r.json() : null)
      .then(result => {
        if (result?.status === "updated") {
          setKws(prev => prev.map((k, i) => i === selIdx ? {...draft} : k));
        }
      })
      .catch(() => {});
  };

  const deletePhrase = () => {
    const phrase = kws[selIdx]?.phrase;
    if (!phrase) return;
    fetch(`/api/keywords/${encodeURIComponent(phrase)}`, {method: "DELETE"})
      .then(r => r.ok ? r.json() : null)
      .then(result => {
        if (result?.status === "deleted") {
          const next = kws.filter((_, i) => i !== selIdx);
          setKws(next);
          const ni = Math.max(0, selIdx - 1);
          setSelIdx(ni);
          setDraft(next[ni] || KEYWORDS[0]);
        }
      })
      .catch(() => {});
  };

  const addPhrase = () => {
    const phrase = "new phrase";
    fetch("/api/keywords", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({phrase, file: "", volume: 0.5}),
    })
      .then(r => r.ok ? r.json() : null)
      .then(result => {
        if (result?.status === "added") {
          const entry = {phrase, file: "", vol: 0.5, cat: "combat"};
          setKws(prev => [...prev, entry]);
          setSelIdx(kws.length);
          setDraft(entry);
        }
      })
      .catch(() => {});
  };

  return (
    <div className="content">
      <div className="view-header">
        <CornerOrnament ornament={THEMES[themeKey].ornament} />
        <div style={{flex: "0 0 auto"}}>
          <div className="scene-label">SPEECH · {kws.length} PHRASES</div>
          <div className="view-title">Keywords</div>
          <div className="view-sub">Map spoken phrases to sound effects</div>
        </div>
        <div style={{flex: 1}} />
        <div className="pill-toggle on listening">
          <div className="gt-led" />
          <span>Vosk · en-us</span>
        </div>
        <button className="btn primary" onClick={addPhrase}>+ New Phrase</button>
      </div>

      <div className="split-pane">
        {/* List pane */}
        <div className="pane">
          <div className="pane-head" style={{flexDirection: "column", alignItems: "stretch", gap: 10}}>
            <input className="input-field" placeholder="Search phrases…" value={q} onChange={(e) => setQ(e.target.value)} />
            <div className="btn-row" style={{flexWrap: "wrap"}}>
              <button className={`btn ghost ${filter === "all" ? "primary" : ""}`} onClick={() => setFilter("all")} style={{padding: "4px 10px", fontSize: 9}}>All</button>
              {Object.entries(KW_CATS).map(([k, c]) => (
                <button key={k}
                  className={`btn ghost ${filter === k ? "primary" : ""}`}
                  style={{padding: "4px 10px", fontSize: 9, borderColor: filter === k ? `hsl(${c.hue}, 60%, 55%)` : undefined, color: filter === k ? `hsl(${c.hue}, 80%, 70%)` : undefined}}
                  onClick={() => setFilter(filter === k ? "all" : k)}>
                  {c.label}
                </button>
              ))}
            </div>
          </div>
          <div className="pane-body">
            <div className="kw-list">
              {filtered.length === 0 && <div className="kw-empty">No phrases match.</div>}
              {filtered.map(k => {
                const cat = KW_CATS[k.cat];
                return (
                  <div key={k.i} className={`kw-item ${selIdx === k.i ? "active" : ""}`} onClick={() => select(k.i)}>
                    <div className="kw-icon">▸</div>
                    <span>{k.phrase}</span>
                    <span className="kw-cat" style={{color: `hsl(${cat.hue}, 70%, 65%)`, borderColor: `hsl(${cat.hue}, 60%, 40%)`}}>{cat.label}</span>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* Editor pane */}
        <div className="pane">
          <div className="pane-head">
            <div className="pane-title">Edit Phrase</div>
            <div style={{flex: 1}} />
            <div className="kw-cat" style={{color: `hsl(${KW_CATS[draft.cat].hue}, 70%, 65%)`, borderColor: `hsl(${KW_CATS[draft.cat].hue}, 60%, 40%)`}}>
              {KW_CATS[draft.cat].label}
            </div>
          </div>
          <div className="pane-body">
            <div className="editor-card">
              <div className="field-row">
                <label>Phrase</label>
                <input className="input-field" value={draft.phrase} onChange={(e) => setDraft({...draft, phrase: e.target.value})} />
              </div>

              <div className="editor-grid">
                <div className="field-row" style={{margin: 0}}>
                  <label>Category</label>
                  <select className="input-field mono" value={draft.cat} onChange={(e) => setDraft({...draft, cat: e.target.value})}>
                    {Object.entries(KW_CATS).map(([k, c]) => <option key={k} value={k}>{c.label}</option>)}
                  </select>
                </div>
                <div className="field-row" style={{margin: 0}}>
                  <label>Volume · {(draft.vol * 100).toFixed(0)}%</label>
                  <HSlider value={draft.vol} onChange={(v) => setDraft({...draft, vol: v})} />
                </div>
              </div>

              <div className="field-row">
                <label>Sound File</label>
                <div style={{display: "grid", gridTemplateColumns: "1fr auto auto", gap: 8}}>
                  <input className="input-field mono" value={draft.file} onChange={(e) => setDraft({...draft, file: e.target.value})} />
                  <button className="btn" onClick={() => {
                    const startDir = draft.file ? draft.file.replace(/[/\\][^/\\]*$/, "") : "";
                    fetch(`/api/browse/file?start=${encodeURIComponent(startDir)}`)
                      .then(r => (r.ok && r.status !== 204) ? r.json() : null)
                      .then(d => { if (d?.path) setDraft(prev => ({...prev, file: d.path})); })
                      .catch(() => {});
                  }}>Browse</button>
                  <button className={`btn ${previewing ? "primary" : ""}`} onClick={() => {
                    setPreviewing(true);
                    setTimeout(() => setPreviewing(false), 1200);
                    fetch("/api/soundboard/trigger", {
                      method: "POST",
                      headers: {"Content-Type": "application/json"},
                      body: JSON.stringify({name: draft.phrase}),
                    }).catch(() => {});
                  }}>
                    {previewing ? "■ Stop" : "▸ Play"}
                  </button>
                </div>
              </div>

              <div className="field-row">
                <label>Waveform Preview</label>
                <div className="strip-wave" style={{height: 56, margin: 0}}>
                  <svg viewBox="0 0 200 56" preserveAspectRatio="none">
                    <path d={waveformPath(draft.phrase.charCodeAt(0) * 31 + draft.phrase.length, 200, 56, 90)}
                      fill={`hsl(${KW_CATS[draft.cat].hue}, 70%, 60%)`} opacity=".85" />
                  </svg>
                  {previewing && <div className="strip-wave-cursor" style={{left: "0%", animation: "shimmer 1.2s linear", animationFillMode: "forwards"}} />}
                </div>
              </div>

              <div className="btn-row" style={{justifyContent: "flex-end"}}>
                <button className="btn danger" onClick={deletePhrase}>✕ Delete</button>
                <div style={{flex: 1}} />
                <button className="btn ghost" onClick={() => setDraft(kws[selIdx])}>Revert</button>
                <button className="btn primary" onClick={saveChanges}>Save Changes</button>
              </div>
            </div>

            <div style={{marginTop: 14, fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)", letterSpacing: ".1em", textTransform: "uppercase"}}>
              Triggered when phrase confidence ≥ 70%. Sounds will play at scene's master mix.
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
window.Keywords = Keywords;
