// yt.jsx — YouTube → Stems pipeline (Single / Batch / Models tabs)

const YT_STEPS = [
  { name: "Fetch",    time: "~0:15" },
  { name: "Decode",   time: "~0:05" },
  { name: "Separate", time: "~1:00" },
  { name: "Export",   time: "~0:10" },
];

const YT_MODELS = [
  { id: "auto",         label: "auto",         desc: "4-stem → re-runs 6-stem if guitar/piano detected" },
  { id: "htdemucs",     label: "htdemucs",     desc: "4-stem standard" },
  { id: "htdemucs_ft",  label: "htdemucs_ft",  desc: "4-stem fine-tuned (best quality)" },
  { id: "htdemucs_6s",  label: "htdemucs_6s",  desc: "6-stem (+ guitar & piano)" },
  { id: "mdx_extra_q",  label: "mdx_extra_q",  desc: "MDX quantised — fastest" },
];

const YT_DEVICES = [
  { id: "auto", label: "auto (GPU if available)" },
  { id: "cuda", label: "cuda (NVIDIA GPU)" },
  { id: "cpu",  label: "cpu" },
];

function _reltime(isoStr) {
  if (!isoStr) return "";
  const diff = Math.round((Date.now() - new Date(isoStr)) / 1000);
  if (diff < 60)    return `${diff}s ago`;
  if (diff < 3600)  return `${Math.round(diff / 60)}m ago`;
  return `${Math.round(diff / 3600)}h ago`;
}

// ── Shared advanced settings panel ──────────────────────────────────────────
function AdvancedSettings({ opts, onChange }) {
  const set = (k, v) => onChange({ ...opts, [k]: v });
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {/* Row 1: model + device + output dir */}
      <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
        <div className="field-row" style={{ margin: 0, flex: "1 1 160px" }}>
          <label>Model</label>
          <select className="input-field" value={opts.model}
            onChange={e => set("model", e.target.value)}>
            {YT_MODELS.map(m => (
              <option key={m.id} value={m.id}>{m.label}</option>
            ))}
          </select>
        </div>
        <div className="field-row" style={{ margin: 0, flex: "1 1 140px" }}>
          <label>Device</label>
          <select className="input-field" value={opts.device}
            onChange={e => set("device", e.target.value)}>
            {YT_DEVICES.map(d => (
              <option key={d.id} value={d.id}>{d.label}</option>
            ))}
          </select>
        </div>
        <div className="field-row" style={{ margin: 0, flex: "2 1 200px" }}>
          <label>Output Directory <span style={{ color: "var(--fg-mute)", fontWeight: 400 }}>(optional)</span></label>
          <input className="input-field mono" value={opts.output_dir}
            onChange={e => set("output_dir", e.target.value)}
            placeholder="default: stems_output/…" />
        </div>
      </div>

      {/* Row 2: checkboxes */}
      <div style={{ display: "flex", gap: 20, flexWrap: "wrap" }}>
        {[
          ["scene_json",     "Generate scene.json"],
          ["keep_original",  "Keep original WAV"],
          ["keep_silent",    "Keep silent stems"],
          ["verbose",        "Verbose output"],
        ].map(([k, label]) => (
          <label key={k} style={{
            display: "flex", alignItems: "center", gap: 6, cursor: "pointer",
            fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--fg-2)",
            letterSpacing: ".08em",
          }}>
            <input type="checkbox" checked={!!opts[k]} onChange={e => set(k, e.target.checked)}
              style={{ accentColor: "var(--accent)", cursor: "pointer" }} />
            {label}
          </label>
        ))}
      </div>

      {/* Row 3: sliders */}
      <div style={{ display: "flex", gap: 20, flexWrap: "wrap" }}>
        <div style={{ flex: "1 1 220px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 3 }}>
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)", letterSpacing: ".1em" }}>
              SILENCE THRESHOLD
            </span>
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--accent)" }}>
              {opts.silence_threshold.toFixed(1)} dBFS
            </span>
          </div>
          <input type="range" min="-80" max="0" step="0.5" value={opts.silence_threshold}
            onChange={e => set("silence_threshold", parseFloat(e.target.value))}
            style={{ width: "100%", accentColor: "var(--accent)" }} />
        </div>
        <div style={{ flex: "1 1 220px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 3 }}>
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)", letterSpacing: ".1em" }}>
              GUITAR/PIANO THRESHOLD
            </span>
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--accent)" }}>
              {opts.threshold.toFixed(2)}
            </span>
          </div>
          <input type="range" min="0" max="1" step="0.01" value={opts.threshold}
            onChange={e => set("threshold", parseFloat(e.target.value))}
            style={{ width: "100%", accentColor: "var(--accent)" }} />
        </div>
      </div>
    </div>
  );
}

// ── Pipeline progress + log ──────────────────────────────────────────────────
function PipelineProgress({ running, step, progress, statusMsg, stems, recentJobs, error, logLines }) {
  const logRef = React.useRef(null);
  React.useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [logLines]);

  const stepCls = (i) => {
    if (i <  step)                   return "done";
    if (i === step && running)       return "active";
    if (i === step && progress >= 1) return "done";
    return "pending";
  };

  return (
    <>
      {error && (
        <div style={{
          background: "rgba(220,20,60,.12)", border: "1px solid var(--danger)",
          borderRadius: "calc(var(--radius) * 1px)", padding: "8px 14px", marginTop: 4,
          fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--danger)", letterSpacing: ".06em",
        }}>
          ✕ {error}
        </div>
      )}

      <div className="yt-pipeline">
        {YT_STEPS.map((s, i) => {
          const cls = stepCls(i);
          return (
            <div key={s.name} className={`yt-step ${cls}`}>
              <div className="yt-step-num">{cls === "done" ? "✓" : i + 1}</div>
              <div className="yt-step-name">{s.name}</div>
              <div className="yt-step-time">{cls === "active" ? "running…" : s.time}</div>
            </div>
          );
        })}
      </div>

      <div className="yt-progress">
        <div className="yt-status-row">
          <span className="yt-status">{statusMsg}</span>
          <span className="yt-pct">{(progress * 100).toFixed(1)}%</span>
        </div>
        <div className="yt-bar"><div className="yt-bar-fill" style={{ width: `${progress * 100}%` }} /></div>
        <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)",
          letterSpacing: ".1em", textTransform: "uppercase" }}>
          {progress >= 1 ? "Complete" : running ? "Processing…" : "Idle"}
        </div>
      </div>

      {/* Live log */}
      {logLines.length > 0 && (
        <div
          ref={logRef}
          style={{
            background: "var(--surface-2)", borderRadius: "calc(var(--radius) * 1px)",
            border: "1px solid var(--border)", padding: "8px 10px",
            fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-2)",
            letterSpacing: ".04em", lineHeight: 1.5,
            maxHeight: 160, overflowY: "auto", whiteSpace: "pre-wrap", wordBreak: "break-all",
          }}
        >
          {logLines.join("\n")}
        </div>
      )}

      {stems.length > 0 && (
        <div className="yt-out">
          <div className="yt-out-head">
            <span>Output</span>
            <span style={{ color: "var(--fg-2)" }}>·</span>
            <span className="yt-out-path">./stems_output/…/</span>
          </div>
          <div className="yt-stem-list">
            {stems.map((s, i) => {
              const hues = { bass: 28, drums: 0, other: 290, guitar: 290, piano: 200, vocals: 50 };
              const hue = hues[s.id] ?? (i * 47 + 30);
              return (
                <div key={s.id} className="yt-stem-item" style={{ "--hue": hue }}>
                  <div className="yt-check">✓</div>
                  <div className="yt-stem-name">{s.id}</div>
                  <div className="yt-stem-mini-wave">
                    <svg viewBox="0 0 200 18" preserveAspectRatio="none">
                      <path d={waveformPath(s.id.charCodeAt(0) * 41 + s.id.length, 200, 18, 80)}
                        fill={`hsl(${hue}, 70%, 60%)`} opacity={.9} />
                    </svg>
                  </div>
                  <div className="yt-stem-size">{s.size}</div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {recentJobs && recentJobs.length > 0 && (
        <div>
          <div className="master-section-title" style={{ marginBottom: 8 }}>Recent Jobs</div>
          <div className="yt-jobs">
            {recentJobs.slice(0, 6).map((j, i) => {
              const label = j.url.replace(/.*[?&]v=/, "").substring(0, 28) || j.url.substring(0, 28);
              const icon = j.status === "done" ? "✓" : j.status === "error" ? "✕" : "—";
              return (
                <div key={j.id || i} className="yt-job">
                  <span className="yt-job-status" style={{ color: j.status === "error" ? "var(--danger)" : undefined }}>{icon}</span>
                  <span className="yt-job-name" title={j.url}>{label}</span>
                  <span>{j.stems_count ? `${j.stems_count} stems` : ""}</span>
                  <span className="yt-job-time">{_reltime(j.finished_at || j.started_at)}</span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </>
  );
}

// ── Single-URL tab ────────────────────────────────────────────────────────────
function SingleTab({ themeKey }) {
  const [url,        setUrl]       = React.useState("");
  const [running,    setRunning]   = React.useState(false);
  const [progress,   setProgress]  = React.useState(0);
  const [step,       setStep]      = React.useState(0);
  const [stems,      setStems]     = React.useState([]);
  const [recentJobs, setRecentJobs] = React.useState([]);
  const [statusMsg,  setStatusMsg] = React.useState("Ready");
  const [error,      setError]     = React.useState("");
  const [logLines,   setLogLines]  = React.useState([]);
  const [doneCount,  setDoneCount] = React.useState(0);
  const [opts, setOpts] = React.useState({
    model: "htdemucs_ft", device: "auto", output_dir: "",
    scene_json: true, keep_original: false, keep_silent: false, verbose: true,
    silence_threshold: -40.0, threshold: 0.3,
  });
  const esRef = React.useRef(null);
  const runningRef = React.useRef(false);
  React.useEffect(() => { runningRef.current = running; }, [running]);

  React.useEffect(() => {
    fetch("/api/yt/jobs")
      .then(r => r.ok ? r.json() : [])
      .then(jobs => {
        const done = jobs.filter(j => j.status !== "running");
        setRecentJobs(done);
        setDoneCount(done.filter(j => j.status === "done").length);
      })
      .catch(() => {});
  }, []);

  const refreshJobs = () => {
    fetch("/api/yt/jobs")
      .then(r => r.ok ? r.json() : [])
      .then(jobs => {
        const done = jobs.filter(j => j.status !== "running");
        setRecentJobs(done);
        setDoneCount(done.filter(j => j.status === "done").length);
      })
      .catch(() => {});
  };

  const start = () => {
    if (!url.trim()) return;
    setRunning(true); setProgress(0); setStep(0); setError(""); setStems([]); setLogLines([]);
    setStatusMsg("Starting…");
    if (esRef.current) { esRef.current.close(); esRef.current = null; }

    fetch("/api/yt/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: url.trim(), ...opts }),
    })
      .then(r => r.json())
      .then(data => {
        if (data.error) { setError(data.error); setRunning(false); setStatusMsg("Error"); return; }
        const es = new EventSource(`/api/yt/status?job_id=${encodeURIComponent(data.job_id)}`);
        esRef.current = es;

        es.addEventListener("progress", e => {
          const d = JSON.parse(e.data);
          if (d.step !== undefined) setStep(d.step);
          if (d.progress !== undefined) setProgress(d.progress);
          if (d.message) setStatusMsg(d.message.substring(0, 80));
          if (d.log)     setLogLines(prev => [...prev.slice(-200), d.log]);
        });
        es.addEventListener("done", e => {
          const d = JSON.parse(e.data);
          setProgress(1); setStep(4); setStems(d.stems || []);
          setStatusMsg("Complete · saved to library"); setRunning(false);
          es.close(); refreshJobs();
        });
        es.addEventListener("error", e => {
          let msg = "Job failed";
          try { msg = JSON.parse(e.data).error || msg; } catch {}
          setError(msg); setStatusMsg("Error"); setRunning(false); es.close();
        });
        es.addEventListener("cancelled", () => {
          setStatusMsg("Cancelled"); setRunning(false); es.close(); refreshJobs();
        });
        es.addEventListener("end", () => es.close());
        es.onerror = () => {
          if (!runningRef.current) return;
          setError("Lost connection to server"); setRunning(false); es.close();
        };
      })
      .catch(err => { setError(String(err)); setRunning(false); setStatusMsg("Error"); });
  };

  const cancel = () => fetch("/api/yt/cancel", { method: "POST" }).catch(() => {});

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div className="yt-input-row">
        <div className="field-row" style={{ margin: 0 }}>
          <label>YouTube URL</label>
          <input className="input-field mono" value={url} onChange={e => setUrl(e.target.value)}
            onKeyDown={e => e.key === "Enter" && !running && start()}
            placeholder="https://youtube.com/watch?v=…" disabled={running} />
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
          <label style={{ fontFamily: "var(--font-mono)", fontSize: 9, letterSpacing: ".2em",
            textTransform: "uppercase", color: "var(--fg-mute)" }}>&nbsp;</label>
          {running
            ? <button className="btn" style={{ padding: "10px 22px", fontSize: 12, color: "var(--danger)" }} onClick={cancel}>■ Cancel</button>
            : <button className="btn primary" style={{ padding: "10px 22px", fontSize: 12 }} onClick={start} disabled={!url.trim()}>▶ Start</button>
          }
        </div>
      </div>

      <AdvancedSettings opts={opts} onChange={setOpts} />

      <PipelineProgress
        running={running} step={step} progress={progress} statusMsg={statusMsg}
        stems={stems} recentJobs={recentJobs} error={error} logLines={logLines}
      />
    </div>
  );
}

// ── Batch tab ─────────────────────────────────────────────────────────────────
function BatchTab() {
  const [urlText, setUrlText] = React.useState("");
  const [running, setRunning] = React.useState(false);
  const [bStatus, setBStatus] = React.useState({ total: 0, done: 0, current: "", errors: [] });
  const [opts, setOpts] = React.useState({
    model: "htdemucs_ft", device: "auto", output_dir: "",
    scene_json: true, keep_original: false, keep_silent: false, verbose: true,
    silence_threshold: -40.0, threshold: 0.3,
  });
  const pollRef = React.useRef(null);

  const pollStatus = () => {
    fetch("/api/yt/batch/status")
      .then(r => r.json())
      .then(d => {
        setBStatus(d);
        if (!d.running) {
          clearInterval(pollRef.current);
          setRunning(false);
        }
      })
      .catch(() => {});
  };

  const start = () => {
    const urls = urlText.split("\n")
      .map(l => l.trim())
      .filter(l => l && !l.startsWith("#") && (l.startsWith("http://") || l.startsWith("https://")));
    if (!urls.length) return;

    fetch("/api/yt/batch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ urls, ...opts }),
    })
      .then(r => r.json())
      .then(d => {
        if (d.error) { alert(d.error); return; }
        setRunning(true);
        setBStatus({ total: d.count, done: 0, current: "", errors: [] });
        pollRef.current = setInterval(pollStatus, 1500);
      })
      .catch(() => {});
  };

  const cancel = () => {
    fetch("/api/yt/batch/cancel", { method: "POST" }).catch(() => {});
  };

  const validCount = urlText.split("\n")
    .filter(l => { const t = l.trim(); return t && !t.startsWith("#") && (t.startsWith("http://") || t.startsWith("https://")); }).length;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div className="field-row" style={{ margin: 0 }}>
        <label>
          YouTube URLs
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 9, color: "var(--fg-mute)",
            marginLeft: 8, letterSpacing: ".12em" }}>
            one per line · lines starting with # are ignored · {validCount} valid
          </span>
        </label>
        <textarea
          className="input-field mono"
          value={urlText}
          onChange={e => setUrlText(e.target.value)}
          disabled={running}
          rows={6}
          style={{ resize: "vertical", minHeight: 100 }}
          placeholder={"https://youtube.com/watch?v=AAA\nhttps://youtube.com/watch?v=BBB\n# this line is ignored"}
        />
      </div>

      <AdvancedSettings opts={opts} onChange={setOpts} />

      {running && (
        <div style={{
          background: "var(--surface-2)", borderRadius: "calc(var(--radius) * 1px)",
          border: "1px solid var(--border)", padding: "12px 14px",
        }}>
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
            <span style={{ fontFamily: "var(--font-display)", fontSize: 12, fontWeight: 700,
              letterSpacing: ".08em" }}>
              Batch Progress
            </span>
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--accent)" }}>
              {bStatus.done} / {bStatus.total}
            </span>
          </div>
          <div className="yt-bar" style={{ marginBottom: 6 }}>
            <div className="yt-bar-fill" style={{ width: `${bStatus.total ? (bStatus.done / bStatus.total * 100) : 0}%` }} />
          </div>
          {bStatus.current && (
            <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)",
              overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              Processing: {bStatus.current}
            </div>
          )}
          {bStatus.errors.length > 0 && (
            <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--danger)", marginTop: 4 }}>
              {bStatus.errors.length} error(s) — check individual job logs
            </div>
          )}
        </div>
      )}

      <div style={{ display: "flex", gap: 8 }}>
        {running
          ? <button className="btn" style={{ color: "var(--danger)" }} onClick={cancel}>■ Cancel Batch</button>
          : <button className="btn primary" onClick={start} disabled={!validCount}>
              ▶ Start Batch ({validCount} URLs)
            </button>
        }
      </div>
    </div>
  );
}

// ── Models tab ────────────────────────────────────────────────────────────────
function ModelsTab() {
  const [models, setModels] = React.useState([]);
  const [dlStatus, setDlStatus] = React.useState({});

  const load = () => {
    fetch("/api/yt/models").then(r => r.json()).then(setModels).catch(() => {});
  };

  React.useEffect(() => { load(); }, []);

  const download = (id) => {
    fetch(`/api/yt/models/${encodeURIComponent(id)}/download`, { method: "POST" })
      .then(r => r.json())
      .then(() => {
        const poll = setInterval(() => {
          fetch(`/api/yt/models/${encodeURIComponent(id)}/status`)
            .then(r => r.json())
            .then(d => {
              setDlStatus(prev => ({ ...prev, [id]: d }));
              if (d.status !== "running") { clearInterval(poll); load(); }
            })
            .catch(() => {});
        }, 1000);
      })
      .catch(() => {});
  };

  const statusDot = (s) => {
    if (s === "cached")    return <span style={{ color: "#4caf50" }}>● Cached</span>;
    if (s === "not_cached") return <span style={{ color: "#ff9800" }}>○ Not cached</span>;
    return <span style={{ color: "var(--fg-mute)" }}>● Unknown</span>;
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)",
        letterSpacing: ".1em", lineHeight: 1.6 }}>
        Pre-download Demucs model weights from HuggingFace Hub.
        Models are cached in ~/.cache/huggingface/hub — only needed once.
      </div>

      {models.map(m => {
        const dl = dlStatus[m.id];
        const busy = dl?.status === "running";
        return (
          <div key={m.id} style={{
            background: "var(--surface-2)", borderRadius: "calc(var(--radius) * 1px)",
            border: "1px solid var(--border)", padding: "12px 14px",
            display: "flex", alignItems: "center", gap: 12,
          }}>
            <div style={{ flex: 1 }}>
              <div style={{ fontFamily: "var(--font-display)", fontSize: 13, fontWeight: 700,
                letterSpacing: ".06em", color: "var(--fg-1)" }}>{m.id}</div>
              <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)",
                marginTop: 2 }}>{m.description} · {m.size}</div>
              {dl?.status === "error" && (
                <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--danger)", marginTop: 2 }}>
                  Error — check log
                </div>
              )}
            </div>
            <div style={{ fontFamily: "var(--font-mono)", fontSize: 10, flexShrink: 0 }}>
              {dl?.status === "running" ? (
                <span style={{ color: "var(--accent)" }}>Downloading…</span>
              ) : (
                statusDot(m.status)
              )}
            </div>
            <button className="btn" style={{ padding: "6px 12px", fontSize: 11, flexShrink: 0 }}
              disabled={busy}
              onClick={() => download(m.id)}>
              {m.status === "cached" ? "Re-verify" : "Download"}
            </button>
          </div>
        );
      })}

      {/* Expanded logs for any active downloads */}
      {Object.entries(dlStatus).filter(([, d]) => d.log).map(([id, d]) => (
        <div key={id} style={{
          background: "var(--surface-2)", borderRadius: "calc(var(--radius) * 1px)",
          border: "1px solid var(--border)", padding: "8px 10px",
          fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-2)",
          letterSpacing: ".04em", lineHeight: 1.5, maxHeight: 140, overflowY: "auto",
          whiteSpace: "pre-wrap",
        }}>
          <div style={{ color: "var(--fg-mute)", marginBottom: 4 }}>{id}</div>
          {d.log}
        </div>
      ))}
    </div>
  );
}

// ── Root YT component ────────────────────────────────────────────────────────
function YT({ themeKey }) {
  const [tab, setTab] = React.useState("single");

  return (
    <div className="content">
      <div className="view-header">
        <CornerOrnament ornament={THEMES[themeKey].ornament} />
        <div style={{ flex: "0 0 auto" }}>
          <div className="scene-label">PIPELINE · YT-DLP + DEMUCS</div>
          <div className="view-title">YouTube → Stems</div>
          <div className="view-sub">Download · separate · save to library</div>
        </div>
      </div>

      {/* Tabs */}
      <div style={{ display: "flex", gap: 4, padding: "0 0 0 0", borderBottom: "1px solid var(--border)",
        marginBottom: 0 }}>
        {[["single", "Single URL"], ["batch", "Batch"], ["models", "Model Manager"]].map(([id, label]) => (
          <button
            key={id}
            onClick={() => setTab(id)}
            style={{
              background: tab === id ? "var(--surface-2)" : "transparent",
              border: "1px solid " + (tab === id ? "var(--border)" : "transparent"),
              borderBottom: tab === id ? "1px solid var(--surface-2)" : "1px solid transparent",
              borderRadius: "calc(var(--radius) * 1px) calc(var(--radius) * 1px) 0 0",
              padding: "8px 16px",
              fontFamily: "var(--font-mono)", fontSize: 11,
              color: tab === id ? "var(--fg-1)" : "var(--fg-mute)",
              letterSpacing: ".1em", textTransform: "uppercase",
              cursor: "pointer",
              marginBottom: "-1px",
            }}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="yt-frame" style={{ borderRadius: "0 calc(var(--radius) * 1px) calc(var(--radius) * 1px) calc(var(--radius) * 1px)" }}>
        <CornerOrnament ornament={THEMES[themeKey].ornament} />
        {tab === "single"  && <SingleTab themeKey={themeKey} />}
        {tab === "batch"   && <BatchTab />}
        {tab === "models"  && <ModelsTab />}
      </div>
    </div>
  );
}

window.YT = YT;
