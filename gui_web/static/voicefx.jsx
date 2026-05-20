// voicefx.jsx — voice effects view

const VFX_PRESETS = [
  { id: "none",       name: "Bypass",     hue: 0,   desc: "No processing", icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"><circle cx="12" cy="12" r="9"/><path d="M5 5l14 14"/></svg> },
  { id: "tunnel",     name: "Tunnel",     hue: 200, desc: "Long delay · echo", icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><ellipse cx="12" cy="12" rx="9" ry="5"/><ellipse cx="12" cy="12" rx="6" ry="3"/><ellipse cx="12" cy="12" rx="3" ry="1.5"/></svg> },
  { id: "cathedral",  name: "Cathedral",  hue: 280, desc: "Long reverb · plate", icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M4 20V11l8-7 8 7v9M9 20v-6h6v6"/></svg> },
  { id: "choir",      name: "Choir",      hue: 240, desc: "Pitch + chorus", icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><circle cx="8" cy="9" r="3"/><circle cx="16" cy="9" r="3"/><path d="M3 20c0-3 2-6 5-6s5 3 5 6M11 20c0-3 2-6 5-6s5 3 5 6"/></svg> },
  { id: "demon",      name: "Demon",      hue: 0,   desc: "Pitch −7 · distort", icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M5 6l3-3 4 2 4-2 3 3v6c0 5-4 9-7 9s-7-4-7-9z"/><circle cx="9" cy="11" r="1.4" fill="currentColor"/><circle cx="15" cy="11" r="1.4" fill="currentColor"/><path d="M9 16l3 2 3-2"/></svg> },
  { id: "whisper",    name: "Whisper",    hue: 160, desc: "HPF · noise gate", icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M3 12h2M19 12h2M12 4l3 4M12 4l-3 4M9 14a3 3 0 1 0 6 0a3 3 0 0 0-6 0M12 17v3"/></svg> },
  { id: "underwater", name: "Underwater", hue: 195, desc: "LPF · phaser",     icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M2 12s2-2 4-2 3 2 5 2 3-2 5-2 3 2 5 2M2 17s2-2 4-2 3 2 5 2 3-2 5-2 3 2 5 2M2 7s2-2 4-2 3 2 5 2 3-2 5-2 3 2 5 2"/></svg> },
  { id: "radio",      name: "Radio",      hue: 30,  desc: "Bandpass · crackle", icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><rect x="3" y="8" width="18" height="11" rx="2"/><circle cx="8" cy="13" r="2.5"/><path d="M14 11h5M14 14h4M14 17h5M9 8l3-5"/></svg> },
];

function VoiceFX({ themeKey }) {
  const [enabled, setEnabled] = React.useState(true);
  const [preset, setPreset] = React.useState("cathedral");
  const [wet, setWet] = React.useState(0.6);
  const [inputDevice, setInputDevice] = React.useState("");
  const [outputDevice, setOutputDevice] = React.useState("");
  const [inputDevices, setInputDevices] = React.useState([]);
  const [outputDevices, setOutputDevices] = React.useState([]);
  const [inLevel, setInLevel] = React.useState(0.5);
  const [outLevel, setOutLevel] = React.useState(0.5);
  const [vfxAvail, setVfxAvail] = React.useState(false);
  const wetTimeoutRef = React.useRef(null);

  // Mount: fetch real backend state, audio devices, subscribe to SSE
  React.useEffect(() => {
    fetch("/api/voicefx/state")
      .then(r => r.ok ? r.json() : null)
      .then(d => {
        if (!d || !d.available) return;
        setVfxAvail(true);
        setEnabled(d.running);
        if (d.preset && d.preset !== "none") setPreset(d.preset);
        setWet(d.dry_wet ?? 0.6);
      })
      .catch(() => {});

    fetch("/api/voicefx/devices")
      .then(r => r.ok ? r.json() : null)
      .then(d => {
        if (!d) return;
        setInputDevices(d.inputs || []);
        setOutputDevices(d.outputs || []);
        if (d.default_input && !inputDevice)  setInputDevice(d.default_input);
        if (d.default_output && !outputDevice) setOutputDevice(d.default_output);
      })
      .catch(() => {});

    const es = new EventSource("/api/events");
    es.addEventListener("voicefx", e => {
      try {
        const d = JSON.parse(e.data);
        if (!d.available) return;
        setVfxAvail(true);
        setInLevel(prev  => prev  * 0.4 + d.input_level  * 0.6);
        setOutLevel(prev => prev  * 0.4 + d.output_level * 0.6);
      } catch {}
    });
    return () => es.close();
  }, []);

  // Simulate levels only when backend is not available
  React.useEffect(() => {
    if (vfxAvail) return;
    const id = setInterval(() => {
      const baseIn = 0.45 + Math.sin(Date.now() * 0.003) * 0.3 + Math.random() * 0.15;
      setInLevel(prev => prev * 0.5 + Math.max(0, Math.min(1, baseIn)) * 0.5);
      const wetGain = enabled ? (preset === "demon" ? 1.2 : preset === "whisper" ? 0.4 : 1.0) : 1.0;
      setOutLevel(prev => prev * 0.5 + Math.max(0, Math.min(1, baseIn * wetGain * (0.7 + wet * 0.4))) * 0.5);
    }, 70);
    return () => clearInterval(id);
  }, [enabled, preset, wet, vfxAvail]);

  const presetData = VFX_PRESETS.find(p => p.id === preset);

  return (
    <div className="content">
      <div className="view-header">
        <CornerOrnament ornament={THEMES[themeKey].ornament} />
        <div style={{flex: "0 0 auto"}}>
          <div className="scene-label">DSP · {enabled ? "LIVE" : "BYPASS"}</div>
          <div className="view-title">Voice FX</div>
          <div className="view-sub">Real-time processing · pedalboard</div>
        </div>
        <div style={{flex: 1}} />
        <div className="readout">
          <div className="ro-pair"><div className="ro-key">LATENCY</div><div className="ro-val">8ms</div></div>
          <div className="ro-sep" />
          <div className="ro-pair"><div className="ro-key">SAMPLE</div><div className="ro-val">48k</div></div>
        </div>
      </div>

      <div className="vfx-grid">
        <div className="vfx-main">
          {/* I/O */}
          <div className="io-row">
            <div className="io-block">
              <label>Input · Microphone</label>
              <select className="input-field mono" value={inputDevice} onChange={(e) => setInputDevice(e.target.value)}>
                {inputDevices.length === 0
                  ? <option value="">{vfxAvail ? "Loading…" : "sounddevice not installed"}</option>
                  : inputDevices.map(d => <option key={d.index} value={d.name}>{d.name}</option>)
                }
              </select>
              <div style={{fontFamily: "var(--font-mono)", fontSize: 9, letterSpacing: ".15em", color: "var(--fg-mute)", textTransform: "uppercase", marginTop: 6}}>
                Input · {(inLevel * 60 - 60).toFixed(1)} dBFS
              </div>
              <div className="io-meter">
                <div className="io-meter-fill" style={{width: "100%"}} />
                <div className="io-meter-mask" style={{width: `${(1 - inLevel) * 100}%`}} />
                <div className="io-meter-ticks">
                  {[20, 40, 60, 80].map(p => <div key={p} className="io-meter-tick" style={{left: `${p}%`}} />)}
                </div>
              </div>
            </div>
            <div className="io-block">
              <label>Output · Speakers</label>
              <select className="input-field mono" value={outputDevice} onChange={(e) => setOutputDevice(e.target.value)}>
                {outputDevices.length === 0
                  ? <option value="">{vfxAvail ? "Loading…" : "sounddevice not installed"}</option>
                  : outputDevices.map(d => <option key={d.index} value={d.name}>{d.name}</option>)
                }
              </select>
              <div style={{fontFamily: "var(--font-mono)", fontSize: 9, letterSpacing: ".15em", color: "var(--fg-mute)", textTransform: "uppercase", marginTop: 6}}>
                Output · {(outLevel * 60 - 60).toFixed(1)} dBFS
              </div>
              <div className="io-meter">
                <div className="io-meter-fill" style={{width: "100%"}} />
                <div className="io-meter-mask" style={{width: `${(1 - outLevel) * 100}%`}} />
                <div className="io-meter-ticks">
                  {[20, 40, 60, 80].map(p => <div key={p} className="io-meter-tick" style={{left: `${p}%`}} />)}
                </div>
              </div>
            </div>
          </div>

          {/* Presets */}
          <div className="preset-grid">
            <div className="master-section-title" style={{marginBottom: 12}}>Effect Preset</div>
            <div className="preset-tiles">
              {VFX_PRESETS.map(p => (
                <div key={p.id}
                  className={`preset-tile ${preset === p.id ? "active" : ""}`}
                  style={{"--p-hue": p.hue}}
                  onClick={() => {
                    setPreset(p.id);
                    fetch("/api/voicefx/preset", {
                      method: "POST",
                      headers: {"Content-Type": "application/json"},
                      body: JSON.stringify({preset: p.id}),
                    }).catch(() => {});
                  }}>
                  <div className="preset-icon">{p.icon}</div>
                  <div className="preset-name">{p.name}</div>
                  <div className="preset-desc">{p.desc}</div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Sidebar */}
        <div className="vfx-side">
          <div className="gs-panel">
            <div className="gs-title">Active Preset</div>
            <div style={{display: "flex", gap: 12, alignItems: "center", padding: "4px 0"}}>
              <div className="preset-icon" style={{"--p-hue": presetData.hue, width: 44, height: 44, flex: "none", color: `hsl(${presetData.hue}, 80%, 70%)`, borderColor: `hsl(${presetData.hue}, 60%, 55%)`}}>
                {React.cloneElement(presetData.icon, {style: {width: 22, height: 22}})}
              </div>
              <div style={{display: "flex", flexDirection: "column", gap: 3, minWidth: 0}}>
                <div style={{fontFamily: "var(--font-display)", fontSize: 13, letterSpacing: ".14em", textTransform: "uppercase", fontWeight: 700, color: `hsl(${presetData.hue}, 80%, 80%)`, textShadow: `0 0 8px hsl(${presetData.hue}, 80%, 60%)`, lineHeight: 1}}>
                  {presetData.name}
                </div>
                <div style={{fontFamily: "var(--font-mono)", fontSize: 9, color: "var(--fg-mute)", letterSpacing: ".12em", textTransform: "uppercase"}}>
                  {presetData.desc}
                </div>
              </div>
            </div>
          </div>

          <div className="gs-panel">
            <div className="gs-title">Mix</div>
            <div style={{display: "flex", flexDirection: "column", gap: 4}}>
              <div style={{display: "flex", justifyContent: "space-between", fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)", letterSpacing: ".15em", textTransform: "uppercase"}}>
                <span>Dry</span>
                <span style={{color: "var(--accent)", textShadow: "var(--accent-glow)"}}>{(wet * 100).toFixed(0)}% wet</span>
                <span>Wet</span>
              </div>
              <HSlider value={wet} onChange={(v) => {
                setWet(v);
                if (wetTimeoutRef.current) clearTimeout(wetTimeoutRef.current);
                wetTimeoutRef.current = setTimeout(() => {
                  fetch("/api/voicefx/drywet", {
                    method: "POST",
                    headers: {"Content-Type": "application/json"},
                    body: JSON.stringify({value: v}),
                  }).catch(() => {});
                }, 150);
              }} />
            </div>
          </div>

          <div className="gs-panel">
            <div className="gs-title">Bypass</div>
            <button className={`big-toggle ${enabled ? "on" : ""}`} onClick={() => {
              const next = !enabled;
              setEnabled(next);
              fetch(next ? "/api/voicefx/start" : "/api/voicefx/stop", {method: "POST"}).catch(() => {});
            }}>
              <div className="bt-led" />
              <div>
                <div className="bt-label">{enabled ? "FX Engaged" : "FX Bypassed"}</div>
                <div className="bt-sub">{enabled ? "Processing live signal" : "Clean passthrough"}</div>
              </div>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
window.VoiceFX = VoiceFX;
