// icons.jsx — small icon set, two visual variants
const _MUSIC_ICON_FANTASY = <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M9 18V6l12-2v12"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>;
const _MUSIC_ICON_MODERN  = <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>;

const Icon = {
  // fantasy / hand-drawn-ish strokes
  fantasy: {
    keywords: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M5 6h14M5 10h10M5 14h14M5 18h8"/><circle cx="19" cy="14" r="1.2" fill="currentColor"/></svg>,
    soundboard: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>,
    gestures: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M9 11V5a1.5 1.5 0 0 1 3 0v6"/><path d="M12 11V4a1.5 1.5 0 0 1 3 0v7"/><path d="M15 11V6a1.5 1.5 0 0 1 3 0v8c0 4-3 7-7 7s-6-2-7-5l-2-4c-.5-1 1-2 2-1l2 2V8a1.5 1.5 0 0 1 3 0v3"/></svg>,
    voicefx: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3M8 21h8"/></svg>,
    mixer: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M5 3v18M12 3v18M19 3v18"/><circle cx="5" cy="8" r="2" fill="currentColor"/><circle cx="12" cy="14" r="2" fill="currentColor"/><circle cx="19" cy="6" r="2" fill="currentColor"/></svg>,
    music: _MUSIC_ICON_FANTASY,
    yt: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M3 8c0-2 1-3 3-3h12c2 0 3 1 3 3v8c0 2-1 3-3 3H6c-2 0-3-1-3-3z"/><path d="M10 9l5 3-5 3z" fill="currentColor"/></svg>,
    setup: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><circle cx="12" cy="12" r="3"/><path d="M19 12l2 1-1 2-2-1M5 12l-2 1 1 2 2-1M12 19v2h0M12 5V3M17 7l1.5-1.5M7 17l-1.5 1.5M17 17l1.5 1.5M7 7L5.5 5.5"/></svg>,
  },
  modern: {
    keywords: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"><path d="M4 7h16M4 12h10M4 17h16"/></svg>,
    soundboard: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"><rect x="3" y="3" width="8" height="8" rx="1.2"/><rect x="13" y="3" width="8" height="8" rx="1.2"/><rect x="3" y="13" width="8" height="8" rx="1.2"/><rect x="13" y="13" width="8" height="8" rx="1.2"/></svg>,
    gestures: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"><path d="M8 11V6.5a1.5 1.5 0 1 1 3 0V11M11 10V4.5a1.5 1.5 0 1 1 3 0V10M14 11V7.5a1.5 1.5 0 1 1 3 0V14a6 6 0 0 1-12 0v-3a1.5 1.5 0 1 1 3 0v1"/></svg>,
    voicefx: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"><rect x="9" y="3" width="6" height="12" rx="3"/><path d="M6 11a6 6 0 0 0 12 0M12 18v3"/></svg>,
    mixer: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"><path d="M5 4v16M12 4v16M19 4v16"/><rect x="3" y="7" width="4" height="3" rx="1" fill="currentColor"/><rect x="10" y="13" width="4" height="3" rx="1" fill="currentColor"/><rect x="17" y="5" width="4" height="3" rx="1" fill="currentColor"/></svg>,
    music: _MUSIC_ICON_MODERN,
    yt: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"><rect x="3" y="5" width="18" height="14" rx="3"/><path d="M10 9l5 3-5 3z" fill="currentColor"/></svg>,
    setup: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.6 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.6-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg>,
  },
};
// ── Art Deco — stepped chrysler chrome, hairline strokes ──
Icon.artdeco = {
  keywords: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.1"><path d="M4 6h16M4 10h12M4 14h16M4 18h10"/><path d="M20 10v8M22 14v4" opacity=".55"/></svg>,
  soundboard: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.1"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><path d="M6.5 6.5h1M17.5 6.5h1M6.5 17.5h1M17.5 17.5h1" stroke="currentColor" strokeWidth="1.5" opacity=".6"/></svg>,
  gestures: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.1"><path d="M9 11V5a1.5 1.5 0 0 1 3 0v6M12 11V4a1.5 1.5 0 0 1 3 0v7M15 11V6a1.5 1.5 0 0 1 3 0v8c0 4-3 7-7 7s-6-2-7-5l-2-4c-.5-1 1-2 2-1l2 2V8a1.5 1.5 0 0 1 3 0v3"/></svg>,
  voicefx: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.1"><rect x="9" y="3" width="6" height="11"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3M8 21h8"/></svg>,
  mixer: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.1"><path d="M5 3v18M12 3v18M19 3v18M3 8h4M3 9h4M10 14h4M10 15h4M17 6h4M17 7h4"/></svg>,
  music: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.1"><path d="M9 18V6l12-2v12"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/><path d="M6 15h6M12 14h6" opacity=".5"/></svg>,
  yt: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.1"><path d="M3 5h18v14H3z"/><path d="M3 7h18M3 17h18" opacity=".5"/><path d="M10 9l5 3-5 3z" fill="currentColor"/></svg>,
  setup: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.1"><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/><path d="M5 5l3 3M16 16l3 3M19 5l-3 3M8 16l-3 3"/><circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="6" opacity=".4"/></svg>,
};

// ── Cyberpunk — angular, beveled corners, neon strokes ──
Icon.cyberpunk = {
  keywords: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"><path d="M3 6l2-2h13l3 3v2M3 10l2-2h11M3 14l2-2h13l3 3M3 18l2-2h10"/></svg>,
  soundboard: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M3 4h6l1 1v5l-1 1H4l-1-1zM14 3h6l1 1v6l-1 1h-6l-1-1V4zM3 14h6l1 1v5l-1 1H4l-1-1zM14 14h6l1 1v5l-1 1h-6l-1-1v-5z"/></svg>,
  gestures: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="miter" strokeLinecap="square"><path d="M9 12V5l1-1h1l1 1v6M12 11V4l1-1h1l1 1v7M15 11V6l1-1h1l1 1v8l-1 4-3 3h-3l-4-2-2-4-2-4 1-1 2 1 2 2V8l1-1h1l1 1v3"/></svg>,
  voicefx: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="miter" strokeLinecap="square"><path d="M10 3h4l2 2v6l-2 3h-4l-2-3V5zM5 11l1 3 2 2h8l2-2 1-3M12 19v2M8 21h8"/></svg>,
  mixer: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="miter" strokeLinecap="square"><path d="M5 3v18M12 3v18M19 3v18"/><path d="M3 7l2-2h2v3l-2 1H3zM10 13l2-2h2v3l-2 1h-2zM17 5l2-2h2v3l-2 1h-2z" fill="currentColor"/></svg>,
  music: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="miter" strokeLinecap="square"><path d="M9 18V5l12-2v13"/><path d="M6 15h6M12 13h6"/><rect x="3" y="15" width="6" height="6"/><rect x="15" y="13" width="6" height="6"/></svg>,
  yt: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="miter" strokeLinecap="square"><path d="M3 6l2-2h14l2 2v10l-2 3H5l-2-3z"/><path d="M10 9l5 3-5 3z" fill="currentColor"/></svg>,
  setup: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="miter"><path d="M12 2l2 3-2 1-2-1zM12 22l2-3-2-1-2 1zM2 12l3-2 1 2-1 2zM22 12l-3-2-1 2 1 2z"/><rect x="9" y="9" width="6" height="6"/></svg>,
};

// ── Noir — minimal, low-contrast strokes ──
Icon.noir = {
  keywords: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round"><path d="M4 7h16M4 12h10M4 17h13"/></svg>,
  soundboard: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.2"><rect x="3" y="3" width="8" height="8" rx="1"/><rect x="13" y="3" width="8" height="8" rx="1"/><rect x="3" y="13" width="8" height="8" rx="1"/><rect x="13" y="13" width="8" height="8" rx="1"/></svg>,
  gestures: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round"><path d="M8 11V6.5a1.5 1.5 0 1 1 3 0V11M11 10V4.5a1.5 1.5 0 1 1 3 0V10M14 11V7.5a1.5 1.5 0 1 1 3 0V14a6 6 0 0 1-12 0v-3a1.5 1.5 0 1 1 3 0v1"/></svg>,
  voicefx: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round"><rect x="9" y="3" width="6" height="12" rx="3"/><path d="M6 11a6 6 0 0 0 12 0M12 18v3M9 21h6"/></svg>,
  mixer: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round"><path d="M5 4v16M12 4v16M19 4v16"/><circle cx="5" cy="9" r="1.8" fill="currentColor"/><circle cx="12" cy="14" r="1.8" fill="currentColor"/><circle cx="19" cy="7" r="1.8" fill="currentColor"/></svg>,
  music: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round"><path d="M9 18V6l12-2v12"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>,
  yt: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.2"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M10 9l5 3-5 3z" fill="currentColor"/></svg>,
  setup: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.2"><circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="8"/></svg>,
};

// ── Wuxia — ink brush calligraphy ──
Icon.wuxia = {
  keywords: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"><path d="M4 6c4 0 12 .2 16 0M3 11c5-.4 10 .2 14 0M5 16c4-.3 8 .1 14 0M5 20c3-.2 6 .1 9 0"/></svg>,
  soundboard: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round"><path d="M3 4q3.5-.6 7 0M14 4q3.5-.6 7 0M3 9q3.5-.6 7 0M14 9q3.5-.6 7 0M3 6.5h7M14 6.5h7M3 15q3.5-.6 7 0M14 15q3.5-.6 7 0M3 17.5h7M14 17.5h7M3 20q3.5-.6 7 0M14 20q3.5-.6 7 0"/></svg>,
  gestures: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"><path d="M5 13q-1-2 1-3t3 1l1-4q.5-2 2.5-1.5T13 8l1-3q.5-2 2.5-1.5T17 6v9q0 5-5 6t-7-3z"/></svg>,
  voicefx: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"><path d="M10 3q2-.4 4 0c2 .5 2 2 2 4v4q0 3-2 3.5t-4 0Q8 14 8 11V7q0-3.5 2-4z"/><path d="M6 11q0 6 6 7t6-7M12 18v3M9 21h6"/></svg>,
  mixer: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"><path d="M5 3v18M12 3v18M19 3v18"/><path d="M3 8q2.5-1 4 0M10 14q2.5-1 4 0M17 6q2.5-1 4 0"/></svg>,
  music: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>,
  yt: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"><path d="M3 7q3-2 9-2t9 2v10q-3 2-9 2t-9-2z"/><path d="M10 9l5 3-5 3z" fill="currentColor"/></svg>,
  setup: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"><circle cx="12" cy="12" r="3.5"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.5 5.5l2 2M16.5 16.5l2 2M5.5 18.5l2-2M16.5 7.5l2-2"/></svg>,
};

// ── Starchart — thin geometric, diamonds and radials ──
Icon.starchart = {
  keywords: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1"><path d="M4 6h16M4 11h11M4 16h16M4 21h9"/><path d="M18 9l1.5 1.5L18 12l-1.5-1.5z" fill="currentColor"/></svg>,
  soundboard: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1"><rect x="3" y="3" width="8" height="8"/><rect x="13" y="3" width="8" height="8"/><rect x="3" y="13" width="8" height="8"/><rect x="13" y="13" width="8" height="8"/><circle cx="7" cy="7" r="1" fill="currentColor"/><circle cx="17" cy="7" r="1" fill="currentColor"/><circle cx="7" cy="17" r="1" fill="currentColor"/><circle cx="17" cy="17" r="1" fill="currentColor"/></svg>,
  gestures: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1"><path d="M12 3l1.5 3-1.5 1.5L10.5 6z" fill="currentColor"/><circle cx="12" cy="14" r="6"/><path d="M12 9v5M9 13l3 1 3-1"/></svg>,
  voicefx: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1"><circle cx="12" cy="9" r="6"/><path d="M12 4l1 2-1 1-1-1zM4 16h16M12 18v3"/></svg>,
  mixer: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1"><path d="M5 3v18M12 3v18M19 3v18"/><path d="M3 8l2-2 2 2-2 2zM10 14l2-2 2 2-2 2zM17 6l2-2 2 2-2 2z" fill="currentColor"/></svg>,
  music: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1"><path d="M9 18V6l12-2v12"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/><path d="M6 15h6M12 14h6" opacity=".5"/></svg>,
  yt: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1"><rect x="3" y="5" width="18" height="14"/><path d="M3 5l18 14M21 5L3 19" opacity=".25"/><path d="M10 9l5 3-5 3z" fill="currentColor"/></svg>,
  setup: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1"><circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="7"/><path d="M12 5v2M12 17v2M5 12h2M17 12h2"/><path d="M7 7l1.5 1.5M15.5 15.5L17 17M7 17l1.5-1.5M15.5 8.5L17 7"/></svg>,
};

// ── Frostwind — Norse runic angular ──
Icon.frostwind = {
  keywords: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="miter"><path d="M5 5h14M5 9l14 0M5 13l10 0M5 17l14 0M5 21l9 0"/></svg>,
  soundboard: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><path d="M6.5 4v5M17.5 4v5M6.5 15v5M17.5 15v5M4 6.5h5M15 6.5h5M4 17.5h5M15 17.5h5" opacity=".5"/></svg>,
  gestures: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M12 3v18M6 6l6 6 6-6M6 18l6-6 6 6"/></svg>,
  voicefx: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M9 3h6v11h-6zM12 3v11M9 6h6M9 9h6M5 11l1 3 2 2h8l2-2 1-3M12 18v3M8 21h8"/></svg>,
  mixer: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M5 3v18M12 3v18M19 3v18"/><path d="M3 8l4-2M10 14l4-2M17 6l4-2M3 12l4 2M10 18l4 2M17 10l4 2" strokeWidth="1.6"/></svg>,
  music: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M9 18V6l12-2v12"/><path d="M9 6l12-2M9 18h-6M15 16h6" opacity=".6"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>,
  yt: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M3 6h18v12H3zM3 6l3-3h12l3 3M3 18l3 3h12l3-3" opacity=".7"/><path d="M10 9l5 3-5 3z" fill="currentColor"/></svg>,
  setup: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M12 2v20M2 12h20M5 5l14 14M19 5L5 19" opacity=".5"/><circle cx="12" cy="12" r="3"/></svg>,
};

// ── Arcadia — glyph-laden, glowing arcane filigree ──
Icon.arcadia = {
  keywords: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round"><path d="M4 7h14M4 12h10M4 17h13"/><path d="M20 7l1 1-1 1M16 12l1 1-1 1M19 17l1 1-1 1" opacity=".7"/></svg>,
  soundboard: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.3"><rect x="3" y="3" width="8" height="8" rx="2"/><rect x="13" y="3" width="8" height="8" rx="2"/><rect x="3" y="13" width="8" height="8" rx="2"/><rect x="13" y="13" width="8" height="8" rx="2"/><path d="M7 5v4M5 7h4M17 5v4M15 7h4M7 15v4M5 17h4M17 15v4M15 17h4" opacity=".6"/></svg>,
  gestures: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round"><circle cx="12" cy="12" r="9" opacity=".5"/><path d="M9 11V5a1.5 1.5 0 0 1 3 0v6M12 11V4a1.5 1.5 0 0 1 3 0v7M15 11V6a1.5 1.5 0 0 1 3 0v8c0 4-3 7-7 7s-6-2-7-5l-2-4c-.5-1 1-2 2-1l2 2V8a1.5 1.5 0 0 1 3 0v3"/></svg>,
  voicefx: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3M8 21h8"/><path d="M11 6h2M11 9h2" opacity=".7"/></svg>,
  mixer: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round"><path d="M5 3v18M12 3v18M19 3v18"/><circle cx="5" cy="8" r="2.2"/><circle cx="12" cy="14" r="2.2"/><circle cx="19" cy="6" r="2.2"/><circle cx="5" cy="8" r=".7" fill="currentColor"/><circle cx="12" cy="14" r=".7" fill="currentColor"/><circle cx="19" cy="6" r=".7" fill="currentColor"/></svg>,
  music: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/><circle cx="6" cy="18" r=".8" fill="currentColor"/><circle cx="18" cy="16" r=".8" fill="currentColor"/></svg>,
  yt: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round"><rect x="3" y="5" width="18" height="14" rx="3"/><path d="M10 9l5 3-5 3z" fill="currentColor"/><path d="M3 8l1-1M21 8l-1-1M3 16l1 1M21 16l-1 1" opacity=".6"/></svg>,
  setup: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.3"><circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="8"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M5 19l1.5-1.5M17.5 6.5L19 5"/></svg>,
};

const PopOut = <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M9 3h4v4M13 3l-6 6M11 9v3a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h3"/></svg>;
window.Icon = Icon;
window.PopOut = PopOut;
