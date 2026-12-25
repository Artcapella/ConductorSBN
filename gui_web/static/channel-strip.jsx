// channel-strip.jsx — vertical fader strip with VU meter, waveform, mute/solo

const StripWaveform = ({ seed, hue, progress }) => {
  const W = 120, H = 28;
  const fg = React.useMemo(() => waveformPath(seed, W, H, 60), [seed]);
  return (
    <div className="strip-wave">
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none">
        <path d={fg} className="strip-wave-bg" style={{fill: `hsl(${hue}, 30%, 22%)`}} />
        <clipPath id={`clip-${seed}`}><rect x="0" y="0" width={W * progress} height={H} /></clipPath>
        <path d={fg} className="strip-wave-fg" style={{fill: `hsl(${hue}, 75%, 60%)`}} clipPath={`url(#clip-${seed})`} />
      </svg>
      <div className="strip-wave-cursor" style={{left: `${progress * 100}%`}} />
    </div>
  );
};

const VUMeter = ({ level, peak }) => {
  // level is 0-1; meter shows a top-mask that hides what's not "lit"
  const lit = Math.max(0, Math.min(1, level));
  const peakPct = Math.max(0, Math.min(1, peak));
  return (
    <div className="vu">
      <div className="vu-channels">
        <div className="vu-ch" style={{"--vu-mask": `${(1 - lit) * 100}%`}}>
          <div className="vu-peak" style={{top: `${(1 - peakPct) * 100}%`}} />
        </div>
        <div className="vu-ch" style={{"--vu-mask": `${(1 - lit * 0.94) * 100}%`}}>
          <div className="vu-peak" style={{top: `${(1 - peakPct * 0.95) * 100}%`}} />
        </div>
      </div>
    </div>
  );
};

const Fader = ({ value, onChange, gestureActive, hue }) => {
  const railRef = React.useRef(null);
  const [drag, setDrag] = React.useState(false);
  const [hover, setHover] = React.useState(false);

  const handle = (e) => {
    const rail = railRef.current;
    if (!rail) return;
    const rect = rail.getBoundingClientRect();
    const y = (e.touches?.[0]?.clientY ?? e.clientY) - rect.top;
    const v = 1 - Math.max(0, Math.min(1, y / rect.height));
    onChange(v);
  };
  const onDown = (e) => { setDrag(true); handle(e); e.preventDefault(); };

  React.useEffect(() => {
    if (!drag) return;
    const move = (e) => handle(e);
    const up = () => setDrag(false);
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
    return () => { window.removeEventListener("mousemove", move); window.removeEventListener("mouseup", up); };
  }, [drag]);

  const ticks = [];
  for (let i = 0; i <= 10; i++) {
    ticks.push(<div key={i} className={`fader-tick ${i % 5 === 0 ? "major" : ""}`} style={{top: `${i * 10}%`}} />);
  }

  const dB = value > 0 ? (20 * Math.log10(value)).toFixed(1) : "-∞";

  return (
    <div
      ref={railRef}
      className={`fader-rail ${gestureActive ? "gesture-active" : ""}`}
      onMouseDown={onDown}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
    >
      {ticks}
      <div className="fader-cap" style={{top: `${(1 - value) * 100}%`}} />
      {(hover || drag) && (
        <div className="bubble" style={{left: -50, top: `calc(${(1 - value) * 100}% - 8px)`}}>
          {dB} dB
        </div>
      )}
    </div>
  );
};

const ChannelStrip = ({ stem, hotkey, value, muted, solo, level, peak, gestureActive, progress, onVol, onMute, onSolo }) => {
  return (
    <div className={`strip ${muted ? "muted" : ""}`} style={{"--hue": stem.hue}}>
      <div className="strip-color-bar" />
      <div className="strip-head">
        <div className="strip-icon">{stem.icon}</div>
        <div className="strip-name">{stem.label}</div>
        {hotkey && <div className="strip-hotkey" title={`${hotkey} toggles this stem`}>{hotkey}</div>}
      </div>
      <StripWaveform seed={stem.id.charCodeAt(0) * 17 + stem.id.charCodeAt(1) * 31} hue={stem.hue} progress={progress} />
      <div className="fader-bay">
        <VUMeter level={level} peak={peak} />
        <Fader value={value} onChange={onVol} gestureActive={gestureActive} hue={stem.hue} />
      </div>
      <div className="strip-foot">
        <div className="strip-val">{(value * 100).toFixed(0)}</div>
        <div className="strip-val" style={{color: `hsl(${stem.hue}, 70%, 60%)`}}>
          {(level * 100).toFixed(0)}
        </div>
        <div className="strip-btns">
          <button className={`strip-mute ${muted ? "on" : ""}`} onClick={onMute}>MUTE</button>
          <button className={`strip-solo ${solo ? "on" : ""}`} onClick={onSolo}>SOLO</button>
        </div>
      </div>
    </div>
  );
};

window.ChannelStrip = ChannelStrip;
window.VUMeter = VUMeter;
