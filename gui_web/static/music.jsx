// music.jsx — Background Music player view

const STATE_LABELS = {
  playing:     "PLAYING",
  paused:      "PAUSED",
  stopped:     "STOPPED",
  fading_in:   "FADE IN",
  fading_out:  "FADE OUT",
};

function Music({ themeKey }) {
  const [available, setAvailable]   = React.useState(false);
  const [folder,    setFolder]      = React.useState("");
  const [playState, setPlayState]   = React.useState("stopped");
  const [track,     setTrack]       = React.useState(null);
  const [trackIdx,  setTrackIdx]    = React.useState(-1);
  const [volume,    setVolume]      = React.useState(0.7);
  const [library,   setLibrary]     = React.useState([]);
  const [bindings,  setBindings]    = React.useState({});

  // Folder modal
  const [folderModal, setFolderModal] = React.useState(false);
  const [folderInput, setFolderInput] = React.useState("");

  // Key-capture: which track index is waiting for a key
  const [capturing, setCapturing] = React.useState(null);

  const volTimerRef = React.useRef(null);

  // ── mount: load state ──
  React.useEffect(() => {
    fetch("/api/music/state")
      .then(r => r.ok ? r.json() : null)
      .then(d => {
        if (!d) return;
        applyState(d);
      })
      .catch(() => {});
  }, []);

  // ── SSE: music events ──
  React.useEffect(() => {
    const es = new EventSource("/api/events");
    es.addEventListener("music", e => {
      try { applyState(JSON.parse(e.data)); } catch {}
    });
    return () => es.close();
  }, []);

  function applyState(d) {
    if (d.available !== undefined) setAvailable(d.available);
    if (d.state     !== undefined) setPlayState(d.state);
    if (d.track     !== undefined) setTrack(d.track);
    if (d.track_index !== undefined) setTrackIdx(d.track_index);
    if (d.volume    !== undefined) setVolume(d.volume);
    if (d.library   !== undefined) setLibrary(d.library);
    if (d.folder    !== undefined) setFolder(d.folder || "");
    if (d.bindings  !== undefined) setBindings(d.bindings || {});
  }

  // ── Key capture for track binding ──
  React.useEffect(() => {
    if (capturing === null) return;
    const handler = e => {
      e.preventDefault();
      if (e.key === "Escape") { setCapturing(null); return; }
      const key = e.key;
      fetch("/api/music/bind", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key, index: capturing }),
      })
        .then(r => r.json())
        .then(d => { if (d.bindings) setBindings(d.bindings); })
        .catch(() => {});
      setCapturing(null);
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [capturing]);

  // ── Global key press → play bound track ──
  React.useEffect(() => {
    if (capturing !== null) return; // don't play while rebinding a key
    const handler = e => {
      if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return;
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const idx = bindings[e.key];
      if (idx !== undefined) transport("play", idx);
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [bindings, capturing]);

  function transport(action, index) {
    const body = index !== undefined ? { action, index } : { action };
    fetch("/api/music/transport", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    })
      .then(r => r.json())
      .then(d => applyState(d))
      .catch(() => {});
  }

  function loadFolder(path) {
    fetch("/api/music/folder", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path }),
    })
      .then(r => r.json())
      .then(d => {
        if (d.library) {
          setLibrary(d.library);
          setFolder(path);
        }
      })
      .catch(() => {});
    setFolderModal(false);
  }

  function onVolumeChange(v) {
    setVolume(v);
    if (volTimerRef.current) clearTimeout(volTimerRef.current);
    volTimerRef.current = setTimeout(() => {
      fetch("/api/music/volume", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ volume: v }),
      }).catch(() => {});
    }, 150);
  }

  function unbind(key) {
    fetch(`/api/music/bind/${encodeURIComponent(key)}`, { method: "DELETE" })
      .then(r => r.json())
      .then(d => { if (d.bindings) setBindings(d.bindings); })
      .catch(() => {});
  }

  const theme = THEMES[themeKey];
  const isPlaying = playState === "playing";
  const stateColor = isPlaying ? "var(--accent)" : undefined;

  return (
    <div className="content">

      {/* ── Header ── */}
      <div className="view-header">
        <CornerOrnament ornament={theme.ornament} />
        <div style={{ flex: "0 0 auto" }}>
          <div className="scene-label">PLAYBACK · {library.length} TRACKS</div>
          <div className="view-title">Background Music</div>
          <div className="view-sub">Local audio library · transport controls</div>
        </div>
        <div style={{ flex: 1 }} />
        <div className="readout">
          <div className="ro-pair">
            <div className="ro-key">STATE</div>
            <div className="ro-val" style={{ color: stateColor }}>
              {STATE_LABELS[playState] || "STOPPED"}
            </div>
          </div>
          <div className="ro-sep" />
          <div className="ro-pair">
            <div className="ro-key">TRACKS</div>
            <div className="ro-val">{library.length}</div>
          </div>
        </div>
      </div>

      <div className="yt-frame">
        <CornerOrnament ornament={theme.ornament} />

        {/* ── Folder row ── */}
        <div style={{ display: "flex", alignItems: "flex-end", gap: 8, marginBottom: 14 }}>
          <div className="field-row" style={{ margin: 0, flex: 1 }}>
            <label>Library Folder</label>
            <input
              className="input-field mono"
              value={folder}
              readOnly
              placeholder="No folder selected — click Browse"
            />
          </div>
          <button
            className="btn"
            style={{ padding: "10px 16px", fontSize: 12, flexShrink: 0 }}
            onClick={() => { setFolderInput(folder); setFolderModal(true); }}
          >
            📁 Browse
          </button>
        </div>

        {/* ── Now-playing bar ── */}
        <div style={{
          background: "var(--surface-2)",
          borderRadius: "calc(var(--radius) * 1px)",
          border: "1px solid var(--border)",
          padding: "14px 16px",
          marginBottom: 14,
        }}>
          {/* Track info */}
          <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 12 }}>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{
                fontFamily: "var(--font-display)", fontSize: 14, fontWeight: 700,
                color: track ? "var(--fg-1)" : "var(--fg-mute)",
                whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis",
                letterSpacing: ".05em",
              }}>
                {track ? track.name : "No track selected"}
              </div>
              <div style={{
                fontFamily: "var(--font-mono)", fontSize: 10, color: stateColor || "var(--fg-mute)",
                letterSpacing: ".12em", textTransform: "uppercase", marginTop: 2,
              }}>
                {STATE_LABELS[playState] || "Stopped"}
              </div>
            </div>

            {/* Fade buttons */}
            <button className="btn" style={{ padding: "6px 10px", fontSize: 11 }}
              onClick={() => transport("fadein")}>↑ Fade In</button>
            <button className="btn" style={{ padding: "6px 10px", fontSize: 11 }}
              onClick={() => transport("fadeout")}>↓ Fade Out</button>
          </div>

          {/* Transport */}
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <div className="transport" style={{ gap: 5 }}>
              <button className="tport-btn" onClick={() => transport("prev")} title="Previous">⏮</button>
              <button
                className={`tport-btn play ${isPlaying ? "active" : ""}`}
                onClick={() => transport(isPlaying ? "pause" : "play")}
                title={isPlaying ? "Pause" : "Play"}
              >
                {isPlaying ? "❚❚" : "▶"}
              </button>
              <button className="tport-btn stop" onClick={() => transport("stop")} title="Stop">■</button>
              <button className="tport-btn" onClick={() => transport("next")} title="Next">⏭</button>
            </div>

            <div style={{ flex: 1 }} />

            {/* Volume */}
            <span style={{
              fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)",
              letterSpacing: ".12em", textTransform: "uppercase", flexShrink: 0,
            }}>Vol</span>
            <input
              type="range" min="0" max="1" step="0.01" value={volume}
              onChange={e => onVolumeChange(parseFloat(e.target.value))}
              style={{ width: 120, accentColor: "var(--accent)", cursor: "pointer" }}
            />
            <span style={{
              fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--accent)",
              width: 36, textAlign: "right", flexShrink: 0,
            }}>
              {(volume * 100).toFixed(0)}%
            </span>
          </div>
        </div>

        {/* ── Track list ── */}
        <div>
          <div className="master-section-title" style={{ marginBottom: 8 }}>
            Tracks
            {!available && library.length === 0 && (
              <span style={{
                fontFamily: "var(--font-mono)", fontSize: 10,
                color: "var(--fg-mute)", marginLeft: 8, letterSpacing: ".1em",
              }}>
                · pygame not installed
              </span>
            )}
          </div>

          {library.length === 0 ? (
            <div style={{
              fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)",
              letterSpacing: ".1em", textTransform: "uppercase", padding: "14px 0",
            }}>
              Browse to a folder containing .mp3 / .wav / .ogg / .flac files
            </div>
          ) : (
            <div style={{
              display: "flex", flexDirection: "column", gap: 3,
              maxHeight: 320, overflowY: "auto",
            }}>
              {library.map((t, i) => {
                const boundKey = Object.entries(bindings).find(([, idx]) => String(idx) === String(i))?.[0];
                const active = trackIdx === i && isPlaying;
                return (
                  <div
                    key={i}
                    style={{
                      display: "flex", alignItems: "center", gap: 8,
                      padding: "7px 10px",
                      background: active ? "rgba(var(--accent-rgb,100,160,255),.1)" : "var(--surface-2)",
                      borderRadius: "calc(var(--radius) * 1px)",
                      border: `1px solid ${active ? "var(--accent)" : "transparent"}`,
                      cursor: "pointer",
                      transition: "border-color .15s, background .15s",
                    }}
                    onClick={() => transport("play", i)}
                  >
                    {/* Number */}
                    <span style={{
                      fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)",
                      flexShrink: 0, width: 22, textAlign: "right",
                    }}>{i + 1}</span>

                    {/* Name */}
                    <span style={{
                      flex: 1, fontFamily: "var(--font-display)", fontSize: 12,
                      color: active ? "var(--accent)" : "var(--fg-1)",
                      letterSpacing: ".04em",
                      overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
                    }}>
                      {t.name}
                    </span>

                    {/* Bound key badge */}
                    {boundKey && (
                      <span
                        style={{
                          fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--accent)",
                          background: "rgba(var(--accent-rgb,100,160,255),.15)",
                          padding: "1px 5px", borderRadius: 3, letterSpacing: ".08em",
                          cursor: "pointer", flexShrink: 0,
                        }}
                        title={`Press to unbind "${boundKey}"`}
                        onClick={e => { e.stopPropagation(); unbind(boundKey); }}
                      >
                        {boundKey} ✕
                      </span>
                    )}

                    {/* Bind key button */}
                    <button
                      className="btn"
                      style={{
                        padding: "3px 8px", fontSize: 10, flexShrink: 0,
                        color: capturing === i ? "var(--accent)" : undefined,
                        borderColor: capturing === i ? "var(--accent)" : undefined,
                      }}
                      title="Bind a keyboard key to play this track"
                      onClick={e => { e.stopPropagation(); setCapturing(i); }}
                    >
                      {capturing === i ? "Press key…" : "⌨"}
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* ── Folder browser modal ── */}
      {folderModal && (
        <div
          style={{
            position: "fixed", inset: 0, background: "rgba(0,0,0,.6)", zIndex: 50,
            display: "flex", alignItems: "center", justifyContent: "center",
          }}
          onClick={() => setFolderModal(false)}
        >
          <div
            style={{
              background: "var(--surface-1)",
              borderRadius: "calc(var(--radius) * 1px)",
              border: "1px solid var(--border)",
              padding: "20px 24px",
              minWidth: 420,
              maxWidth: 560,
            }}
            onClick={e => e.stopPropagation()}
          >
            <div style={{
              fontFamily: "var(--font-display)", fontSize: 13, fontWeight: 700,
              letterSpacing: ".1em", textTransform: "uppercase", marginBottom: 14,
              color: "var(--fg-1)",
            }}>
              Music Library Folder
            </div>
            <div style={{
              fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)",
              letterSpacing: ".1em", marginBottom: 8,
            }}>
              Paste the full path to a folder containing audio files
            </div>
            <input
              className="input-field mono"
              style={{ width: "100%", marginBottom: 14, boxSizing: "border-box" }}
              value={folderInput}
              onChange={e => setFolderInput(e.target.value)}
              onKeyDown={e => {
                if (e.key === "Enter")  loadFolder(folderInput.trim());
                if (e.key === "Escape") setFolderModal(false);
              }}
              placeholder="C:\Users\…\Music  or  /home/user/music"
              autoFocus
            />
            <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
              <button className="btn" onClick={() => setFolderModal(false)}>Cancel</button>
              <button
                className="btn primary"
                disabled={!folderInput.trim()}
                onClick={() => loadFolder(folderInput.trim())}
              >
                Load Library
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

window.Music = Music;
