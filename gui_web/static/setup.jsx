// setup.jsx — Setup & diagnostics view

function Setup({ themeKey }) {
  const [status,   setStatus]   = React.useState(null);
  const [pkgLog,   setPkgLog]   = React.useState([]);
  const [pkgBusy,  setPkgBusy]  = React.useState(false);
  const [assetDl,  setAssetDl]  = React.useState({});   // key → {running, log, done, error}
  const [copied,   setCopied]   = React.useState(false);
  const pkgPollRef = React.useRef(null);
  const assetPollRef = React.useRef({});
  const logRef = React.useRef(null);

  const load = () => {
    fetch("/api/setup/status")
      .then(r => r.ok ? r.json() : null)
      .then(d => { if (d && !d.error) setStatus(d); })
      .catch(() => {});
  };

  React.useEffect(() => { load(); }, []);

  // Scroll log to bottom
  React.useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [pkgLog]);

  const installPackages = () => {
    if (pkgBusy) return;
    setPkgBusy(true);
    setPkgLog(["Starting installation…"]);
    fetch("/api/setup/packages/install", { method: "POST" })
      .then(r => r.json())
      .then(d => {
        if (d.error) { setPkgLog([`Error: ${d.error}`]); setPkgBusy(false); return; }
        pkgPollRef.current = setInterval(() => {
          fetch("/api/setup/packages/log")
            .then(r => r.json())
            .then(d => {
              setPkgLog(d.log || []);
              if (!d.running) {
                clearInterval(pkgPollRef.current);
                setPkgBusy(false);
                load(); // refresh status dots
              }
            })
            .catch(() => {});
        }, 800);
      })
      .catch(() => { setPkgBusy(false); });
  };

  const downloadAsset = (key) => {
    if (assetDl[key]?.running) return;
    setAssetDl(prev => ({ ...prev, [key]: { running: true, log: "", done: false, error: false } }));
    fetch(`/api/setup/asset/${encodeURIComponent(key)}/download`, { method: "POST" })
      .then(r => r.json())
      .then(d => {
        if (d.error) {
          setAssetDl(prev => ({ ...prev, [key]: { running: false, log: d.error, done: true, error: true } }));
          return;
        }
        assetPollRef.current[key] = setInterval(() => {
          fetch(`/api/setup/asset/${encodeURIComponent(key)}/status`)
            .then(r => r.json())
            .then(s => {
              setAssetDl(prev => ({ ...prev, [key]: s }));
              if (!s.running) {
                clearInterval(assetPollRef.current[key]);
                load();
              }
            })
            .catch(() => {});
        }, 800);
      })
      .catch(() => {
        setAssetDl(prev => ({ ...prev, [key]: { running: false, log: "Request failed", done: true, error: true } }));
      });
  };

  const copyPath = (text) => {
    navigator.clipboard?.writeText(text).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    }).catch(() => {});
  };

  const theme = THEMES[themeKey];

  // ── Missing counts for header badges ──
  const missingPkgs   = status ? status.packages.filter(p => !p.installed).length : 0;
  const missingAssets = status ? status.assets.filter(a => !a.present && a.has_url).length : 0;

  return (
    <div className="content">
      <div className="view-header">
        <CornerOrnament ornament={theme.ornament} />
        <div style={{ flex: "0 0 auto" }}>
          <div className="scene-label">SYSTEM · DIAGNOSTICS</div>
          <div className="view-title">Setup</div>
          <div className="view-sub">Package status · FFmpeg · assets · CLI</div>
        </div>
        <div style={{ flex: 1 }} />
        <div className="readout">
          {missingPkgs > 0 && (
            <div className="ro-pair">
              <div className="ro-key">MISSING</div>
              <div className="ro-val" style={{ color: "var(--danger)" }}>{missingPkgs} pkgs</div>
            </div>
          )}
          {missingAssets > 0 && (
            <>
              {missingPkgs > 0 && <div className="ro-sep" />}
              <div className="ro-pair">
                <div className="ro-key">ASSETS</div>
                <div className="ro-val" style={{ color: "#ff9800" }}>{missingAssets}</div>
              </div>
            </>
          )}
        </div>
      </div>

      <div className="yt-frame" style={{ display: "flex", flexDirection: "column", gap: 20 }}>
        <CornerOrnament ornament={theme.ornament} />

        {/* ── Packages ── */}
        <section>
          <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 10 }}>
            <div style={{ fontFamily: "var(--font-display)", fontSize: 13, fontWeight: 700,
              letterSpacing: ".08em", flex: 1 }}>Python Packages</div>
            <button
              className="btn primary"
              style={{ padding: "7px 16px", fontSize: 11 }}
              onClick={installPackages}
              disabled={pkgBusy}
            >
              {pkgBusy ? "Installing…" : "Install Missing / Update yt-dlp"}
            </button>
            <button className="btn" style={{ padding: "7px 12px", fontSize: 11 }} onClick={load}>↺ Refresh</button>
          </div>

          {status && (
            <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)",
              letterSpacing: ".04em", marginBottom: 8, wordBreak: "break-all" }}>
              {status.stems_python_ok
                ? <>Stems Python: {status.stems_python}{status.yt_dlp_version && <> · yt-dlp {status.yt_dlp_version}</>}</>
                : <span style={{ color: "var(--danger)" }}>
                    Stems Python {status.stems_python ? `failed to start: ${status.stems_python}` : "not found — re-install ConductorSBN"}
                  </span>}
            </div>
          )}

          {status ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
              {status.packages.map(p => (
                <div key={p.import_name} style={{
                  display: "flex", alignItems: "center", gap: 8,
                  fontFamily: "var(--font-mono)", fontSize: 11, padding: "5px 0",
                  borderBottom: "1px solid var(--border)",
                }}>
                  <span style={{ color: p.installed ? "#4caf50" : "#ff9800", fontSize: 14, flexShrink: 0 }}>
                    {p.installed ? "✓" : "○"}
                  </span>
                  <span style={{ color: "var(--fg-1)", width: 110, flexShrink: 0 }}>{p.pip_name}</span>
                  <span style={{ color: "var(--fg-mute)", flex: 1 }}>{p.description}</span>
                  {!p.installed && (
                    <span style={{ color: "#ff9800", letterSpacing: ".1em", fontSize: 9,
                      textTransform: "uppercase" }}>missing</span>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)",
              letterSpacing: ".1em" }}>Loading…</div>
          )}

          {/* Install log */}
          {pkgLog.length > 0 && (
            <div
              ref={logRef}
              style={{
                marginTop: 10, background: "var(--surface-2)",
                borderRadius: "calc(var(--radius) * 1px)", border: "1px solid var(--border)",
                padding: "8px 10px", fontFamily: "var(--font-mono)", fontSize: 10,
                color: "var(--fg-2)", letterSpacing: ".04em", lineHeight: 1.5,
                maxHeight: 150, overflowY: "auto", whiteSpace: "pre-wrap",
              }}
            >
              {pkgLog.join("\n")}
            </div>
          )}
        </section>

        {/* ── FFmpeg ── */}
        <section>
          <div style={{ fontFamily: "var(--font-display)", fontSize: 13, fontWeight: 700,
            letterSpacing: ".08em", marginBottom: 10 }}>
            FFmpeg
          </div>

          {status && (
            <>
              <div style={{ display: "flex", gap: 16, marginBottom: 10, flexWrap: "wrap" }}>
                <div style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}>
                  <span style={{ color: status.ffmpeg_on_path ? "#4caf50" : "var(--fg-mute)" }}>
                    {status.ffmpeg_on_path ? "✓" : "○"}
                  </span>
                  {" "}System PATH
                </div>
                <div style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}>
                  <span style={{ color: status.ffmpeg_bundled ? "#4caf50" : "var(--fg-mute)" }}>
                    {status.ffmpeg_bundled ? "✓" : "○"}
                  </span>
                  {" "}Bundled (installer)
                </div>
              </div>

              {/* Bundled FFmpeg path + add to PATH instructions */}
              {status.ffmpeg_dir && (
                <div style={{
                  background: "var(--surface-2)", borderRadius: "calc(var(--radius) * 1px)",
                  border: "1px solid var(--border)", padding: "12px 14px", marginBottom: 10,
                }}>
                  <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)",
                    letterSpacing: ".1em", textTransform: "uppercase", marginBottom: 6 }}>
                    Bundled FFmpeg directory
                  </div>
                  <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                    <code style={{ flex: 1, fontFamily: "var(--font-mono)", fontSize: 11,
                      color: "var(--fg-1)", background: "var(--surface-1)",
                      padding: "4px 8px", borderRadius: 3, wordBreak: "break-all" }}>
                      {status.ffmpeg_dir}
                    </code>
                    <button className="btn" style={{ padding: "5px 10px", fontSize: 10, flexShrink: 0 }}
                      onClick={() => copyPath(status.ffmpeg_dir)}>
                      {copied ? "Copied!" : "Copy Path"}
                    </button>
                  </div>

                  <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)",
                    letterSpacing: ".08em", marginTop: 10, lineHeight: 1.7 }}>
                    <div style={{ color: "var(--fg-2)", marginBottom: 4 }}>
                      If antivirus blocked automatic PATH setup, add the directory manually:
                    </div>
                    {[
                      "1. Copy the path above",
                      "2. Open Start → search \"Edit the system environment variables\"",
                      "3. Click \"Environment Variables…\"",
                      "4. Under System Variables, select Path → Edit",
                      "5. Click New → paste the path → OK on all dialogs",
                      "6. Restart the app",
                    ].map((s, i) => (
                      <div key={i}>{s}</div>
                    ))}
                  </div>
                </div>
              )}

              {!status.ffmpeg_on_path && !status.ffmpeg_bundled && (
                <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "#ff9800",
                  letterSpacing: ".08em", lineHeight: 1.7 }}>
                  FFmpeg not found. Install via the bundled installer, or download from ffmpeg.org and add to PATH.
                </div>
              )}
            </>
          )}
        </section>

        {/* ── Assets ── */}
        <section>
          <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 10 }}>
            <div style={{ fontFamily: "var(--font-display)", fontSize: 13, fontWeight: 700,
              letterSpacing: ".08em", flex: 1 }}>App Assets</div>
            <button
              className="btn primary"
              style={{ padding: "7px 16px", fontSize: 11 }}
              onClick={() => {
                if (!status) return;
                status.assets.filter(a => !a.present && a.has_url).forEach(a => downloadAsset(a.key));
              }}
              disabled={!status || status.assets.every(a => a.present || !a.has_url)}
            >
              Download All Missing
            </button>
          </div>

          {status ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {status.assets.map(a => {
                const dl = assetDl[a.key];
                return (
                  <div key={a.key}>
                    <div style={{
                      display: "flex", alignItems: "center", gap: 10,
                      background: "var(--surface-2)", borderRadius: "calc(var(--radius) * 1px)",
                      border: "1px solid var(--border)", padding: "10px 12px",
                    }}>
                      <span style={{ color: a.present ? "#4caf50" : "#ff9800", fontSize: 14, flexShrink: 0 }}>
                        {a.present ? "✓" : "○"}
                      </span>
                      <div style={{ flex: 1 }}>
                        <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--fg-1)" }}>
                          {a.label}
                          <span style={{ color: "var(--fg-mute)", marginLeft: 6 }}>({a.size_hint})</span>
                        </div>
                        <div style={{ fontFamily: "var(--font-mono)", fontSize: 9, color: "var(--fg-mute)",
                          letterSpacing: ".1em", marginTop: 2 }}>{a.description}</div>
                      </div>
                      {dl?.running ? (
                        <span style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--accent)" }}>
                          Downloading…
                        </span>
                      ) : (
                        <button
                          className="btn"
                          style={{ padding: "5px 12px", fontSize: 10, flexShrink: 0,
                            opacity: !a.has_url ? 0.4 : 1 }}
                          disabled={!a.has_url || dl?.running}
                          title={!a.has_url ? "No download URL configured" : undefined}
                          onClick={() => downloadAsset(a.key)}
                        >
                          {a.present ? "Re-download" : "Download"}
                        </button>
                      )}
                    </div>
                    {/* Asset download log */}
                    {dl?.log && (
                      <div style={{
                        background: "var(--surface-2)",
                        borderRadius: "0 0 calc(var(--radius) * 1px) calc(var(--radius) * 1px)",
                        border: "1px solid var(--border)", borderTop: "none",
                        padding: "6px 12px", fontFamily: "var(--font-mono)", fontSize: 10,
                        color: dl.error ? "var(--danger)" : "var(--fg-mute)",
                        maxHeight: 80, overflowY: "auto", whiteSpace: "pre-wrap",
                      }}>
                        {dl.log}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)" }}>Loading…</div>
          )}
        </section>

        {/* ── CLI / About ── */}
        <section>
          <div style={{ fontFamily: "var(--font-display)", fontSize: 13, fontWeight: 700,
            letterSpacing: ".08em", marginBottom: 8 }}>CLI & About</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 6,
            fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--fg-2)",
            lineHeight: 1.7 }}>
            <div>
              <span style={{ color: "var(--fg-mute)" }}>Python: </span>
              {status?.python_version || "…"}
            </div>
            <div>
              <span style={{ color: "var(--fg-mute)" }}>Run the web server: </span>
              <code style={{ background: "var(--surface-2)", padding: "1px 6px", borderRadius: 3 }}>
                python web_main.py
              </code>
            </div>
            <div>
              <span style={{ color: "var(--fg-mute)" }}>YT→Stems CLI: </span>
              <code style={{ background: "var(--surface-2)", padding: "1px 6px", borderRadius: 3 }}>
                python core/yt_to_stems.py --help
              </code>
            </div>
            <div style={{ color: "var(--fg-mute)", fontSize: 10, marginTop: 4 }}>
              ConductorSBN v2.0 · Web UI
            </div>
          </div>
        </section>

      </div>
    </div>
  );
}

window.Setup = Setup;
