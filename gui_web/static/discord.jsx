// discord.jsx — Discord voice channel integration panel

function Discord({ themeKey }) {
  const [status,      setStatus]      = React.useState("disconnected");
  const [botUser,     setBotUser]     = React.useState(null);
  const [token,       setToken]       = React.useState("");
  const [tokenSaved,  setTokenSaved]  = React.useState(false);
  const [guilds,      setGuilds]      = React.useState([]);
  const [selGuild,    setSelGuild]    = React.useState("");
  const [selChannel,  setSelChannel]  = React.useState("");
  const [latency,     setLatency]     = React.useState(0);
  const [errMsg,      setErrMsg]      = React.useState("");
  const [available,   setAvailable]   = React.useState(false);
  const [busy,        setBusy]        = React.useState(false);

  const isConnected = ["connected", "joined", "playing"].includes(status);
  const isInChannel = ["joined", "playing"].includes(status);

  // ── SSE listener ──────────────────────────────────────────────────────────
  React.useEffect(() => {
    const es = new EventSource("/api/events");
    es.addEventListener("discord", e => {
      try {
        const d = JSON.parse(e.data);
        setAvailable(!!d.available);
        setStatus(d.status || "disconnected");
        setBotUser(d.bot_user || null);
        setLatency(d.latency_ms || 0);
        setTokenSaved(!!d.token_saved);
        if (d.error) setErrMsg(d.error);
        if (["connected","joined","playing"].includes(d.status)) setErrMsg("");
      } catch {}
    });
    return () => es.close();
  }, []);

  // ── Fetch channel list once connected ────────────────────────────────────
  React.useEffect(() => {
    if (!isConnected) { setGuilds([]); return; }
    fetch("/api/discord/targets")
      .then(r => r.ok ? r.json() : null)
      .then(d => {
        if (!d || d.error) return;
        const gs = d.guilds || [];
        setGuilds(gs);
        if (!selGuild && gs.length > 0) {
          setSelGuild(gs[0].id);
          if (gs[0].channels?.length > 0) setSelChannel(gs[0].channels[0].id);
        }
      })
      .catch(() => {});
  }, [isConnected]);

  // ── Handlers ─────────────────────────────────────────────────────────────
  const handleConnect = () => {
    setBusy(true);
    setErrMsg("");
    const body = token ? { token } : {};
    fetch("/api/discord/connect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    })
      .then(r => r.json())
      .then(d => {
        setBusy(false);
        if (d.error) setErrMsg(d.error);
      })
      .catch(e => { setBusy(false); setErrMsg(String(e)); });
  };

  const handleJoin = () => {
    if (!selChannel || !selGuild) return;
    setErrMsg("");
    fetch("/api/discord/join", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ guild_id: selGuild, channel_id: selChannel }),
    })
      .then(r => r.json())
      .then(d => { if (d.error) setErrMsg(d.error); })
      .catch(e => setErrMsg(String(e)));
  };

  const handleLeave = () => {
    setErrMsg("");
    fetch("/api/discord/leave", { method: "POST" })
      .then(r => r.json())
      .then(d => { if (d.error) setErrMsg(d.error); })
      .catch(e => setErrMsg(String(e)));
  };

  const handleDisconnect = () => {
    setErrMsg("");
    fetch("/api/discord/leave", { method: "POST" }).catch(() => {});
  };

  // ── Derived ───────────────────────────────────────────────────────────────
  const currentGuild = guilds.find(g => g.id === selGuild);
  const channels     = currentGuild?.channels || [];

  const statusDot = status === "playing"    ? "var(--accent)"    :
                    isConnected             ? "#57f287"          :
                    status === "connecting" ? "#faa61a"          :
                    status === "error"      ? "#ed4245"          : "var(--fg-mute)";

  const statusLabel = status === "playing"    ? `Playing · ${latency} ms` :
                      status === "joined"     ? "Joined (tap active)" :
                      status === "connected"  ? `Connected as ${botUser || "bot"}` :
                      status === "connecting" ? "Connecting…" :
                      status === "error"      ? "Error" : "Disconnected";

  // ── Not available ─────────────────────────────────────────────────────────
  if (!available) {
    return (
      <div className="content">
        <div className="panel">
          <div className="panel-title">Discord Voice</div>
          <div style={{ padding: "20px 16px", color: "var(--fg-mute)", fontFamily: "var(--font-mono)", fontSize: 12, lineHeight: 1.7 }}>
            discord.py, PyNaCl, or soxr not installed.
            <br /><br />
            <code style={{ background: "var(--surface2)", padding: "4px 8px", borderRadius: 4, display: "block", marginTop: 4 }}>
              pip install "discord.py[voice]" soxr
            </code>
            <br />
            Then run <code style={{ background: "var(--surface2)", padding: "2px 6px", borderRadius: 3 }}>python setup_discord.py</code> to verify opus.
          </div>
        </div>
      </div>
    );
  }

  // ── Main panel ────────────────────────────────────────────────────────────
  return (
    <div className="content">
      <div className="panel">
        <div className="panel-title">Discord Voice</div>

        {/* Status row */}
        <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "0 16px 14px" }}>
          <div style={{ width: 8, height: 8, borderRadius: "50%", background: statusDot, flexShrink: 0 }} />
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, textTransform: "uppercase", letterSpacing: 1 }}>
            {statusLabel}
          </span>
          {isConnected && (
            <button
              className="tport-btn"
              onClick={handleDisconnect}
              title="Disconnect bot"
              style={{ marginLeft: "auto", width: 28, height: 28, fontSize: 13 }}
            >✕</button>
          )}
        </div>

        {/* Error banner */}
        {errMsg && (
          <div style={{ margin: "0 16px 12px", padding: "8px 12px", background: "rgba(237,66,69,.15)", border: "1px solid rgba(237,66,69,.4)", borderRadius: 4, fontFamily: "var(--font-mono)", fontSize: 11, color: "#ed4245" }}>
            {errMsg}
          </div>
        )}

        {/* Token + Connect (shown when disconnected) */}
        {!isConnected && (
          <div style={{ padding: "0 16px 16px" }}>
            <div style={{ marginBottom: 6, fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)", textTransform: "uppercase", letterSpacing: 1 }}>
              Bot Token {tokenSaved && <span style={{ color: "#57f287" }}>· saved</span>}
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <input
                className="input-field mono"
                type="password"
                placeholder={tokenSaved ? "Token saved — leave blank to reuse" : "Paste bot token here…"}
                value={token}
                onChange={e => setToken(e.target.value)}
                onKeyDown={e => { if (e.key === "Enter") handleConnect(); }}
                style={{ flex: 1, fontSize: 11 }}
              />
              <button
                className="tport-btn"
                onClick={handleConnect}
                disabled={busy || (!token && !tokenSaved)}
                style={{ minWidth: 80 }}
              >
                {busy ? "…" : "Connect"}
              </button>
            </div>
          </div>
        )}

        {/* Server + channel selectors (shown when connected) */}
        {isConnected && (
          <div style={{ padding: "0 16px 16px" }}>
            <div style={{ display: "flex", gap: 8, marginBottom: 10 }}>
              <div style={{ flex: 1 }}>
                <div style={{ marginBottom: 4, fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)", textTransform: "uppercase", letterSpacing: 1 }}>Server</div>
                <select
                  className="input-field mono"
                  value={selGuild}
                  onChange={e => {
                    setSelGuild(e.target.value);
                    const g = guilds.find(g => g.id === e.target.value);
                    setSelChannel(g?.channels?.[0]?.id || "");
                  }}
                  style={{ width: "100%", fontSize: 11 }}
                >
                  {guilds.length === 0 && <option value="">No servers found</option>}
                  {guilds.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}
                </select>
              </div>
              <div style={{ flex: 1 }}>
                <div style={{ marginBottom: 4, fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)", textTransform: "uppercase", letterSpacing: 1 }}>Voice Channel</div>
                <select
                  className="input-field mono"
                  value={selChannel}
                  onChange={e => setSelChannel(e.target.value)}
                  style={{ width: "100%", fontSize: 11 }}
                >
                  {channels.length === 0 && <option value="">No channels (check bot perms)</option>}
                  {channels.map(ch => <option key={ch.id} value={ch.id}>{ch.name}</option>)}
                </select>
              </div>
            </div>

            {!isInChannel ? (
              <button
                className="tport-btn play"
                onClick={handleJoin}
                disabled={!selChannel}
                style={{ width: "100%" }}
              >
                Join Channel
              </button>
            ) : (
              <button
                className="tport-btn stop"
                onClick={handleLeave}
                style={{ width: "100%" }}
              >
                Leave Channel
              </button>
            )}
          </div>
        )}

        {/* Playing indicator */}
        {status === "playing" && (
          <div style={{ padding: "0 16px 14px", fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--fg-mute)", lineHeight: 1.6 }}>
            Mixer audio is live in Discord.
            Stem toggles, hotkeys, and gestures affect the call instantly.
            {latency > 0 && (
              <div style={{ marginTop: 4, color: latency < 120 ? "var(--accent)" : "#faa61a" }}>
                Voice latency: {latency} ms
              </div>
            )}
          </div>
        )}

        {/* Footer hint */}
        <div style={{ padding: "10px 16px", borderTop: "1px solid var(--border)", fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--fg-mute)", lineHeight: 1.6 }}>
          Bot requires <strong>Connect</strong> + <strong>Speak</strong> in the target channel.
          No privileged intents needed.
        </div>
      </div>
    </div>
  );
}

window.Discord = Discord;
