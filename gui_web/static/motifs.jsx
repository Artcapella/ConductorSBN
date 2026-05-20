// motifs.jsx — Motif Stems bar (embedded in mixer master panel)

function _motifLabel(m) {
  return m.display_name || `${m.scene_name} › ${m.stem_id}`;
}

function MotifBar({ themeKey }) {
  const [motifs,     setMotifs]     = React.useState([]);
  const [scenes,     setScenes]     = React.useState([]);
  const [active,     setActive]     = React.useState({});   // idx → bool
  const [addOpen,    setAddOpen]    = React.useState(false);
  const [pickedScene, setPickedScene] = React.useState(null);
  const [renaming,   setRenaming]   = React.useState(null); // {idx, value}
  const [charStem,   setCharStem]   = React.useState("");   // "" = none
  const [ctxMenu,    setCtxMenu]    = React.useState(null); // {x, y, idx}

  const applyMotifs = (newMotifs) => {
    setMotifs(newMotifs);
    const idxSet = new Set(newMotifs.map(m => m.idx));
    setActive(prev =>
      Object.fromEntries(Object.entries(prev).filter(([k]) => idxSet.has(Number(k))))
    );
  };

  const load = () => {
    fetch("/api/motifs")
      .then(r => r.json())
      .then(d => {
        applyMotifs(d.motifs || []);
        const sc = d.scenes || [];
        setScenes(sc);
        setPickedScene(prev => prev || (sc.length > 0 ? sc[0] : null));
      })
      .catch(() => {});
  };

  React.useEffect(() => { load(); }, []);

  // Close context menu on outside click
  React.useEffect(() => {
    if (!ctxMenu) return;
    const h = () => setCtxMenu(null);
    window.addEventListener("click", h, true);
    return () => window.removeEventListener("click", h, true);
  }, [!!ctxMenu]);

  const toggleMotif = (m) => {
    const isActive = !!active[m.idx];
    if (isActive) {
      const key = `${m.scene_id}::${m.stem_id}`;
      fetch(`/api/mixer/extra_stem/${encodeURIComponent(key)}`, { method: "DELETE" }).catch(() => {});
      setActive(prev => ({ ...prev, [m.idx]: false }));
      if (charStem === String(m.idx)) setCharStem("");
    } else {
      fetch("/api/mixer/extra_stem", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scene_dir: m.scene_dir, stem_id: m.stem_id }),
      }).catch(() => {});
      setActive(prev => ({ ...prev, [m.idx]: true }));
    }
  };

  const addMotif = (scene, stem_id) => {
    fetch("/api/motifs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scene_id:   scene.id,
        scene_dir:  scene.path,
        scene_name: scene.name,
        stem_id,
      }),
    })
      .then(r => r.json())
      .then(d => { if (d.motifs) applyMotifs(d.motifs); })
      .catch(() => {});
    setAddOpen(false);
  };

  const deleteMotif = (idx) => {
    fetch(`/api/motifs/${idx}`, { method: "DELETE" })
      .then(r => r.json())
      .then(d => { if (d.motifs) applyMotifs(d.motifs); })
      .catch(() => {});
    setCtxMenu(null);
  };

  const startRename = (idx) => {
    const m = motifs.find(x => x.idx === idx);
    setRenaming({ idx, value: m ? _motifLabel(m) : "" });
    setCtxMenu(null);
  };

  const commitRename = () => {
    if (!renaming) return;
    fetch(`/api/motifs/${renaming.idx}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ display_name: renaming.value.trim() }),
    })
      .then(r => r.json())
      .then(d => { if (d.motifs) applyMotifs(d.motifs); })
      .catch(() => {});
    setRenaming(null);
  };

  const onCharStemChange = (val) => {
    // Deactivate previous char stem via mixer API
    if (charStem !== "" && charStem !== val) {
      const prev = motifs.find(m => String(m.idx) === charStem);
      if (prev) {
        const key = `${prev.scene_id}::${prev.stem_id}`;
        fetch(`/api/mixer/extra_stem/${encodeURIComponent(key)}`, { method: "DELETE" }).catch(() => {});
        setActive(p => ({ ...p, [prev.idx]: false }));
      }
    }
    setCharStem(val);
    if (val !== "") {
      const m = motifs.find(x => String(x.idx) === val);
      if (m) {
        fetch("/api/mixer/extra_stem", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ scene_dir: m.scene_dir, stem_id: m.stem_id }),
        }).catch(() => {});
        setActive(p => ({ ...p, [m.idx]: true }));
      }
    }
  };

  const ITEM_HOVER_STYLE = { background: "var(--surface-2)" };
  const [hoverCtx, setHoverCtx] = React.useState(null);

  return (
    <>
      {/* Motif buttons row */}
      <div style={{ display: "flex", alignItems: "center", gap: 4, flexWrap: "wrap", minHeight: 30 }}>
        {motifs.length === 0 && (
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 9,
            color: "var(--fg-mute)", letterSpacing: ".1em" }}>
            No motifs
          </span>
        )}
        {motifs.map(m => {
          const isActive = !!active[m.idx];
          const label = _motifLabel(m);
          const short = label.length > 14 ? label.slice(0, 13) + "…" : label;

          if (renaming && renaming.idx === m.idx) {
            return (
              <input
                key={m.idx}
                autoFocus
                value={renaming.value}
                onChange={e => setRenaming(r => ({ ...r, value: e.target.value }))}
                onBlur={commitRename}
                onKeyDown={e => {
                  if (e.key === "Enter") commitRename();
                  if (e.key === "Escape") setRenaming(null);
                }}
                style={{
                  fontFamily: "var(--font-mono)", fontSize: 10,
                  background: "var(--surface-2)", color: "var(--fg-1)",
                  border: "1px solid var(--accent)", borderRadius: 4,
                  padding: "3px 7px", width: 100, outline: "none",
                }}
              />
            );
          }

          return (
            <button
              key={m.idx}
              className="motif-btn"
              title={label}
              onClick={() => toggleMotif(m)}
              onContextMenu={e => {
                e.preventDefault();
                setCtxMenu({ x: e.clientX, y: e.clientY, idx: m.idx });
              }}
              style={isActive
                ? { background: "var(--accent)", color: "#fff", borderColor: "var(--accent)" }
                : {}}
            >
              {short}
            </button>
          );
        })}

        {/* Add (+) button */}
        <button
          className="motif-btn"
          title="Add motif stem"
          onClick={() => { load(); setAddOpen(true); }}
          style={{ fontWeight: 700, fontSize: 14, padding: "1px 8px", opacity: 0.65 }}
        >
          +
        </button>
      </div>

      {/* Character stem dropdown */}
      {motifs.length > 0 && (
        <div style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 5 }}>
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 9,
            color: "var(--fg-mute)", letterSpacing: ".08em", flexShrink: 0 }}>
            CHARACTER
          </span>
          <select
            value={charStem}
            onChange={e => onCharStemChange(e.target.value)}
            style={{
              flex: 1, fontFamily: "var(--font-mono)", fontSize: 10,
              background: "var(--surface-2)", color: "var(--fg-1)",
              border: "1px solid var(--border)", borderRadius: 4,
              padding: "3px 6px", outline: "none", cursor: "pointer",
            }}
          >
            <option value="">— none —</option>
            {motifs.map(m => (
              <option key={m.idx} value={String(m.idx)}>{_motifLabel(m)}</option>
            ))}
          </select>
        </div>
      )}

      {/* Right-click context menu */}
      {ctxMenu && (
        <div
          style={{
            position: "fixed", zIndex: 1000,
            left: ctxMenu.x, top: ctxMenu.y,
            background: "var(--surface-1)", border: "1px solid var(--border)",
            borderRadius: 5, padding: "4px 0",
            boxShadow: "0 6px 20px rgba(0,0,0,.5)",
            fontFamily: "var(--font-mono)", fontSize: 11, minWidth: 100,
          }}
          onContextMenu={e => e.preventDefault()}
        >
          {[
            { label: "Rename", color: "var(--fg-1)", action: () => startRename(ctxMenu.idx) },
            { label: "Delete", color: "var(--danger)", action: () => deleteMotif(ctxMenu.idx) },
          ].map(item => (
            <div
              key={item.label}
              style={{
                padding: "7px 16px", cursor: "pointer", color: item.color,
                background: hoverCtx === item.label ? "var(--surface-2)" : "transparent",
              }}
              onMouseEnter={() => setHoverCtx(item.label)}
              onMouseLeave={() => setHoverCtx(null)}
              onClick={item.action}
            >
              {item.label}
            </div>
          ))}
        </div>
      )}

      {/* Add Motif modal */}
      {addOpen && (
        <div
          style={{
            position: "fixed", inset: 0, zIndex: 500,
            background: "rgba(0,0,0,.55)", display: "flex",
            alignItems: "center", justifyContent: "center",
          }}
          onClick={e => { if (e.target === e.currentTarget) setAddOpen(false); }}
        >
          <div style={{
            background: "var(--surface-1)", border: "1px solid var(--border)",
            borderRadius: "calc(var(--radius) * 1px)", padding: 22,
            width: 360, maxWidth: "90vw",
            boxShadow: "0 8px 36px rgba(0,0,0,.65)",
          }}>
            <div style={{ fontFamily: "var(--font-display)", fontSize: 13, fontWeight: 700,
              letterSpacing: ".08em", marginBottom: 16 }}>
              Add Motif Stem
            </div>

            {scenes.length === 0 ? (
              <div style={{ fontFamily: "var(--font-mono)", fontSize: 10,
                color: "var(--fg-mute)", lineHeight: 1.8, marginBottom: 16 }}>
                No scenes found in <code style={{ background: "var(--surface-2)",
                  padding: "1px 5px", borderRadius: 3 }}>stems_output/</code>.<br />
                Run YT → Stems first to generate scene files.
              </div>
            ) : (
              <>
                <div style={{ fontFamily: "var(--font-mono)", fontSize: 10,
                  color: "var(--fg-mute)", letterSpacing: ".08em", marginBottom: 5 }}>
                  SONG
                </div>
                <select
                  value={pickedScene ? pickedScene.id : ""}
                  onChange={e => setPickedScene(scenes.find(s => s.id === e.target.value) || null)}
                  style={{
                    width: "100%", fontFamily: "var(--font-mono)", fontSize: 11,
                    background: "var(--surface-2)", color: "var(--fg-1)",
                    border: "1px solid var(--border)", borderRadius: 4,
                    padding: "7px 8px", marginBottom: 16, outline: "none", cursor: "pointer",
                  }}
                >
                  {scenes.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>

                {pickedScene && pickedScene.stems.length > 0 && (
                  <>
                    <div style={{ fontFamily: "var(--font-mono)", fontSize: 10,
                      color: "var(--fg-mute)", letterSpacing: ".08em", marginBottom: 8 }}>
                      STEM — click to add
                    </div>
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 18 }}>
                      {pickedScene.stems.map(sid => (
                        <button
                          key={sid}
                          className="btn"
                          style={{ padding: "5px 14px", fontSize: 11 }}
                          onClick={() => addMotif(pickedScene, sid)}
                        >
                          {sid}
                        </button>
                      ))}
                    </div>
                  </>
                )}
              </>
            )}

            <div style={{ display: "flex", justifyContent: "flex-end" }}>
              <button
                className="btn"
                style={{ padding: "6px 16px", fontSize: 11 }}
                onClick={() => setAddOpen(false)}
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

window.MotifBar = MotifBar;
