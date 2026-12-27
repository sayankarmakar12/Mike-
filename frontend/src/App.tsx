/* Copyright (c) 2026 Sayan. All Rights Reserved. */
import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Activity,
  Bell,
  Brain,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Crosshair,
  Eye,
  MessageSquare,
  Mic,
  MicOff,
  Play,
  Plus,
  RefreshCw,
  Send,
  Settings2,
  Sparkles,
  Trash2,
  Volume2,
  VolumeX,
  Wrench,
} from 'lucide-react';
import {
  addMemory,
  addReminder,
  askScreen,
  completeReminder,
  deleteMemory,
  executeTool,
  fetchActions,
  fetchHealth,
  fetchMemories,
  fetchPilotControls,
  fetchReminders,
  fetchSettings,
  fetchTools,
  runPilot,
  saveSettings,
  sendChat,
  speakText,
  type ActionLog,
  type HealthInfo,
  type MemoryItem,
  type PilotControl,
  type ReminderItem,
  type SettingsData,
  type ToolSchema,
} from './api';
import { NeuralOrb, type OrbMode } from './components/NeuralOrb';

type PageId = 'hud' | 'chat' | 'tools' | 'pilot' | 'memory' | 'dashboard' | 'settings';
type ChatLine = { role: 'user' | 'assistant'; text: string; meta?: string; ts: number };

const NAV_ITEMS: Array<{ id: PageId; label: string; icon: typeof Sparkles }> = [
  { id: 'hud', label: 'Voice HUD', icon: Sparkles },
  { id: 'chat', label: 'Chat', icon: MessageSquare },
  { id: 'tools', label: 'Tools & Agents', icon: Wrench },
  { id: 'pilot', label: 'Pilot Control', icon: Crosshair },
  { id: 'memory', label: 'Memory & Tasks', icon: Bell },
  { id: 'dashboard', label: 'System Status', icon: Activity },
  { id: 'settings', label: 'Settings', icon: Settings2 },
];

const ACCENTS = [
  { id: 'red', label: 'Mike Red', hex: '#ff2a1f' },
  { id: 'blue', label: 'Neon Blue', hex: '#2f9bff' },
  { id: 'cyan', label: 'Arc Cyan', hex: '#3ee6ff' },
  { id: 'crimson', label: 'Crimson', hex: '#ff4d5e' },
  { id: 'gold', label: 'Gold', hex: '#ffc247' },
  { id: 'emerald', label: 'Emerald', hex: '#3dffa8' },
  { id: 'violet', label: 'Violet', hex: '#b388ff' },
];

const QUICK_PROMPTS = [
  'Who are you?',
  'Check my system status',
  'Tell me a short productivity tip',
  'What can you help me automate on Windows?',
];

const QUICK_APPS = ['calculator', 'notepad', 'chrome', 'edge', 'vscode', 'terminal', 'settings', 'explorer'];

const OPENROUTER_FREE = [
  'nvidia/nemotron-3.5-lightning:free',
  'google/gemma-4-26b-a4b-it:free',
  'z-ai/glm-5.3:free',
  'nvidia/nemotron-3-ultra-550b-a55b:free',
];

export function App() {
  const [page, setPage] = useState<PageId>('hud');
  const [collapsed, setCollapsed] = useState(false);
  const [accent, setAccent] = useState(() => localStorage.getItem('mike.accent') || '#ff2a1f');
  const [orbMode, setOrbMode] = useState<OrbMode>('idle');
  const [speakOn, setSpeakOn] = useState(true);
  const [preferLocal, setPreferLocal] = useState(false);
  const [listening, setListening] = useState(false);
  const [draft, setDraft] = useState('');

  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [tools, setTools] = useState<ToolSchema[]>([]);
  const [actions, setActions] = useState<ActionLog[]>([]);
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [reminders, setReminders] = useState<ReminderItem[]>([]);
  const [settingsData, setSettingsData] = useState<SettingsData | null>(null);
  const [form, setForm] = useState<Record<string, string>>({});
  const [savedNotice, setSavedNotice] = useState('');

  const [toolArgs, setToolArgs] = useState<Record<string, string>>({});
  const [toolResults, setToolResults] = useState<Record<string, string>>({});

  const [controls, setControls] = useState<PilotControl[]>([]);
  const [pilotCmd, setPilotCmd] = useState('open calculator');
  const [pilotOut, setPilotOut] = useState('');

  const [memKey, setMemKey] = useState('');
  const [memVal, setMemVal] = useState('');
  const [remText, setRemText] = useState('');
  const [remMins, setRemMins] = useState('15');

  const [messages, setMessages] = useState<ChatLine[]>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem('mike.chat') || 'null');
      if (Array.isArray(saved) && saved.length) return saved;
    } catch {
      /* ignore */
    }
    return [
      {
        role: 'assistant',
        text: 'Mike is online, sir. Speak through the orb, switch tabs on the left, or type any command.',
        meta: 'System',
        ts: Date.now(),
      },
    ];
  });

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const recogRef = useRef<any>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const refreshAll = useCallback(async () => {
    try {
      const [h, a, m, r] = await Promise.all([
        fetchHealth(),
        fetchActions(30),
        fetchMemories(),
        fetchReminders(false),
      ]);
      setHealth(h);
      setActions(a);
      setMemories(m);
      setReminders(r);
    } catch {
      /* server starting */
    }
  }, []);

  useEffect(() => {
    document.documentElement.style.setProperty('--acc', accent);
    localStorage.setItem('mike.accent', accent);
  }, [accent]);

  useEffect(() => {
    localStorage.setItem('mike.chat', JSON.stringify(messages.slice(-40)));
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  useEffect(() => {
    void refreshAll();
    void fetchTools().then(setTools);
    void fetchSettings().then((s) => {
      setSettingsData(s);
      setForm({ ...s.values });
    });
    const id = window.setInterval(refreshAll, 7000);
    return () => window.clearInterval(id);
  }, [refreshAll]);

  const playVoice = useCallback(
    async (text: string) => {
      if (!speakOn || !text.trim()) {
        setOrbMode('idle');
        return;
      }
      try {
        setOrbMode('speaking');
        const blob = await speakText(text);
        const url = URL.createObjectURL(blob);
        const audio = audioRef.current || new Audio();
        audioRef.current = audio;
        audio.src = url;
        audio.onended = () => {
          URL.revokeObjectURL(url);
          setOrbMode('idle');
        };
        await audio.play();
      } catch {
        setOrbMode('idle');
      }
    },
    [speakOn],
  );

  const handleSend = useCallback(
    async (raw?: string) => {
      const text = (raw ?? draft).trim();
      if (!text) return;
      setDraft('');
      const next: ChatLine[] = [...messages, { role: 'user', text, ts: Date.now() }];
      setMessages(next);
      setOrbMode('thinking');
      try {
        if (/^pilot\b/i.test(text)) {
          const cmd = text.replace(/^pilot\s*[:,-]?\s*/i, '');
          const result = await runPilot(cmd);
          setMessages([...next, { role: 'assistant', text: result, meta: 'Pilot', ts: Date.now() }]);
          await playVoice(result);
          void refreshAll();
          return;
        }
        const resp = await sendChat(
          next.slice(-14).map((m) => ({ role: m.role, content: m.text })),
          preferLocal,
        );
        const meta = resp.meta?.model ? `${resp.meta.provider} · ${resp.meta.model}` : undefined;
        setMessages([...next, { role: 'assistant', text: resp.text, meta, ts: Date.now() }]);
        await playVoice(resp.text);
        void refreshAll();
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        setOrbMode('error');
        setMessages([...next, { role: 'assistant', text: `Error: ${msg}`, ts: Date.now() }]);
        window.setTimeout(() => setOrbMode('idle'), 2000);
      }
    },
    [draft, messages, playVoice, preferLocal, refreshAll],
  );

  const toggleMic = () => {
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setMessages((m) => [
        ...m,
        { role: 'assistant', text: 'Voice recognition is not supported in this browser; please type instead.', ts: Date.now() },
      ]);
      return;
    }
    if (listening && recogRef.current) {
      recogRef.current.stop();
      setListening(false);
      setOrbMode('idle');
      return;
    }
    const rec = new SpeechRec();
    rec.lang = 'en-US';
    rec.interimResults = false;
    rec.onstart = () => {
      setListening(true);
      setOrbMode('listening');
    };
    rec.onresult = (e: any) => {
      const heard = e.results?.[0]?.[0]?.transcript || '';
      if (heard) void handleSend(heard);
    };
    rec.onerror = () => {
      setListening(false);
      setOrbMode('idle');
    };
    rec.onend = () => setListening(false);
    recogRef.current = rec;
    rec.start();
  };

  const handleScreenLook = async () => {
    setOrbMode('thinking');
    try {
      const text = await askScreen('Briefly describe what is visible on my screen.');
      setMessages((m) => [...m, { role: 'assistant', text, meta: 'Local Vision (Ollama)', ts: Date.now() }]);
      await playVoice(text);
    } catch {
      setOrbMode('idle');
    }
  };

  const handleRunTool = async (t: ToolSchema) => {
    const name = t.function.name;
    const raw = (toolArgs[name] || '').trim();
    const props = Object.keys(t.function.parameters.properties || {});
    let args: Record<string, unknown> = {};
    if (raw) {
      if (raw.startsWith('{')) {
        try {
          args = JSON.parse(raw);
        } catch {
          setToolResults((r) => ({ ...r, [name]: 'Invalid JSON input.' }));
          return;
        }
      } else if (props.length > 0) {
        args[props[0]] = raw;
      }
    }
    setToolResults((r) => ({ ...r, [name]: 'Running...' }));
    const res = await executeTool(name, args);
    setToolResults((r) => ({ ...r, [name]: res }));
    void refreshAll();
  };

  const activeTitle = NAV_ITEMS.find((n) => n.id === page)?.label || 'Mike';

  return (
    <div className={`app-layout ${collapsed ? 'collapsed' : ''}`}>
      <div className="bg-grid" />

      {/* Sidebar Navigation */}
      <aside className="sidebar">
        <div className="brand-row">
          <img src="/mike-icon.svg" alt="Mike" className="brand-logo" />
          {!collapsed && (
            <div className="brand-text">
              <div className="brand-name">MIKE</div>
              <div className="brand-copy">© 2026 Sayan</div>
            </div>
          )}
        </div>

        <nav className="nav-list" aria-label="Primary navigation">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              className={`nav-btn ${page === id ? 'active' : ''}`}
              onClick={() => setPage(id)}
              title={label}
            >
              <Icon size={18} />
              {!collapsed && <span>{label}</span>}
            </button>
          ))}
        </nav>

        <div className="nav-footer">
          <button
            className="collapse-btn"
            onClick={() => setCollapsed((c) => !c)}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight size={15} /> : <><ChevronLeft size={15} /> <span>Collapse</span></>}
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="content-shell">
        <header className="topbar">
          <div className="topbar-left">
            <h1 className="page-title">{activeTitle}</h1>
            <div className="pill-row">
              <span className={`pill ${health?.ok ? 'ok' : 'warn'}`}>
                <span className="dot" /> {health ? health.mode.toUpperCase() : 'CONNECTING'}
              </span>
              <span className={`pill ${health?.ollama_ok ? 'ok' : 'warn'}`}>
                Ollama: {health?.local_model || 'offline'}
              </span>
              <span className={`pill ${health?.cloud_ready ? 'ok' : 'warn'}`}>
                OpenRouter: {health?.cloud_ready ? 'connected' : 'add key'}
              </span>
            </div>
          </div>
          <div className="topbar-right">
            <button
              className={`btn ${preferLocal ? 'primary' : ''}`}
              onClick={() => setPreferLocal((v) => !v)}
              title="Toggle Local Ollama Only"
            >
              <Brain size={14} /> {preferLocal ? 'Local Only' : 'Auto Hybrid'}
            </button>
            <button className="btn" onClick={handleScreenLook} title="Read screen locally">
              <Eye size={14} /> Screen
            </button>
            <button className="btn" onClick={() => setSpeakOn((v) => !v)} title="Toggle voice reply">
              {speakOn ? <Volume2 size={14} /> : <VolumeX size={14} />}
            </button>
          </div>
        </header>

        <main className="view-body">
          {/* 1. VOICE HUD */}
          {page === 'hud' && (
            <div className="hud-grid">
              <section className="card" style={{ display: 'flex', flexDirection: 'column', minHeight: 0 }}>
                <h2 className="card-title">
                  <span>Transcript</span>
                  <button
                    className="btn"
                    style={{ padding: '3px 8px', fontSize: 10 }}
                    onClick={() =>
                      setMessages([{ role: 'assistant', text: 'Conversation cleared, sir.', meta: 'System', ts: Date.now() }])
                    }
                  >
                    Clear
                  </button>
                </h2>
                <div className="msg-list">
                  {messages.slice(-16).map((m, i) => (
                    <div key={i} className={`msg-bubble ${m.role === 'user' ? 'user' : 'mike'}`}>
                      <div className="msg-head">
                        <b>{m.role === 'user' ? 'You' : 'Mike'}</b>
                        <span>{m.meta || ''}</span>
                      </div>
                      {m.text}
                    </div>
                  ))}
                  <div ref={bottomRef} />
                </div>
              </section>

              <section className="hud-center">
                <div className="orb-wrap">
                  <button className="orb-trigger" onClick={toggleMic} aria-label="Toggle microphone">
                    <NeuralOrb mode={orbMode} color={accent} />
                  </button>
                  <div className="hud-state">
                    {orbMode === 'idle' ? 'Standby · Click orb or type' : orbMode}
                  </div>
                  <div className="hud-controls">
                    <button className={`btn ${listening ? 'primary' : ''}`} onClick={toggleMic}>
                      {listening ? <MicOff size={14} /> : <Mic size={14} />} {listening ? 'Listening' : 'Talk'}
                    </button>
                    <button className="btn" onClick={() => setPage('pilot')}>
                      <Crosshair size={14} /> Pilot Mode
                    </button>
                    <button className="btn" onClick={handleScreenLook}>
                      <Eye size={14} /> Read Screen
                    </button>
                  </div>
                </div>

                <form
                  className="composer"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void handleSend();
                  }}
                >
                  <button type="button" className="icon-square" onClick={toggleMic} title="Voice input">
                    {listening ? <MicOff size={16} /> : <Mic size={16} />}
                  </button>
                  <input
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    placeholder="Ask Mike anything, or type 'pilot open calculator'..."
                  />
                  <button type="submit" className="icon-square" aria-label="Send">
                    <Send size={16} />
                  </button>
                </form>
              </section>

              <section className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12, minHeight: 0 }}>
                <div>
                  <h2 className="card-title">System</h2>
                  <div className="grid-2" style={{ gap: 8 }}>
                    <div className="stat-box" style={{ padding: 10 }}>
                      <div className="stat-label">CPU</div>
                      <div className="stat-val" style={{ fontSize: 18 }}>{health ? `${health.system.cpu_percent}%` : '—'}</div>
                    </div>
                    <div className="stat-box" style={{ padding: 10 }}>
                      <div className="stat-label">RAM</div>
                      <div className="stat-val" style={{ fontSize: 18 }}>{health ? `${health.system.ram_percent}%` : '—'}</div>
                    </div>
                    <div className="stat-box" style={{ padding: 10 }}>
                      <div className="stat-label">Disk</div>
                      <div className="stat-val" style={{ fontSize: 18 }}>{health ? `${health.system.disk_percent}%` : '—'}</div>
                    </div>
                    <div className="stat-box" style={{ padding: 10 }}>
                      <div className="stat-label">Latency</div>
                      <div className="stat-val" style={{ fontSize: 18 }}>
                        {health?.last?.latency_ms ? `${health.last.latency_ms}ms` : '—'}
                      </div>
                    </div>
                  </div>
                </div>

                <div style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' }}>
                  <h2 className="card-title">Activity Log</h2>
                  <div className="msg-list">
                    {actions.length === 0 && <div className="list-item">No tool calls yet.</div>}
                    {actions.slice(0, 8).map((a) => (
                      <div key={a.id} className="list-item" style={{ flexDirection: 'column', gap: 2 }}>
                        <b style={{ color: 'var(--acc)' }}>{a.tool}</b>
                        <span style={{ color: 'var(--muted)' }}>{a.result.slice(0, 85)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </section>
            </div>
          )}

          {/* 2. CHAT */}
          {page === 'chat' && (
            <div className="card" style={{ flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0, gap: 12 }}>
              <div className="card-title">
                <span>Mike Conversation Workspace</span>
                <div className="chip-row">
                  {QUICK_PROMPTS.map((q) => (
                    <button key={q} className="chip" onClick={() => void handleSend(q)}>
                      {q}
                    </button>
                  ))}
                </div>
              </div>
              <div className="msg-list">
                {messages.map((m, i) => (
                  <div key={i} className={`msg-bubble ${m.role === 'user' ? 'user' : 'mike'}`}>
                    <div className="msg-head">
                      <b>{m.role === 'user' ? 'You' : 'Mike'}</b>
                      <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                        {m.meta && <span>{m.meta}</span>}
                        {m.role === 'assistant' && (
                          <button
                            className="btn"
                            style={{ padding: '2px 7px', fontSize: 10 }}
                            onClick={() => void playVoice(m.text)}
                          >
                            <Volume2 size={11} /> Speak
                          </button>
                        )}
                      </div>
                    </div>
                    {m.text}
                  </div>
                ))}
                <div ref={bottomRef} />
              </div>
              <form
                className="composer"
                style={{ maxWidth: '100%' }}
                onSubmit={(e) => {
                  e.preventDefault();
                  void handleSend();
                }}
              >
                <button type="button" className="icon-square" onClick={toggleMic}>
                  {listening ? <MicOff size={16} /> : <Mic size={16} />}
                </button>
                <input
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  placeholder="Message Mike..."
                />
                <button type="submit" className="icon-square">
                  <Send size={16} />
                </button>
              </form>
            </div>
          )}

          {/* 3. TOOLS & AGENTS */}
          {page === 'tools' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              <div className="card-title">
                <span>All Registered Mike Tools ({tools.length})</span>
                <button className="btn" onClick={() => void fetchTools().then(setTools)}>
                  <RefreshCw size={13} /> Refresh
                </button>
              </div>
              <div className="grid-3">
                {tools.map((t) => {
                  const name = t.function.name;
                  const props = Object.keys(t.function.parameters.properties || {});
                  return (
                    <div key={name} className="card" style={{ display: 'flex', flexDirection: 'column', gap: 9 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <b style={{ color: 'var(--acc)', fontSize: 13 }}>{name}</b>
                        <button className="btn primary" style={{ padding: '4px 10px' }} onClick={() => void handleRunTool(t)}>
                          <Play size={12} /> Run
                        </button>
                      </div>
                      <div style={{ fontSize: 12, color: 'var(--muted)', lineHeight: 1.4 }}>{t.function.description}</div>
                      {props.length > 0 && (
                        <input
                          className="input"
                          placeholder={`${props[0]} (or JSON)`}
                          value={toolArgs[name] || ''}
                          onChange={(e) => setToolArgs((a) => ({ ...a, [name]: e.target.value }))}
                        />
                      )}
                      {toolResults[name] && (
                        <pre
                          style={{
                            margin: 0,
                            padding: 8,
                            borderRadius: 8,
                            fontSize: 11,
                            background: 'rgba(0,0,0,0.35)',
                            whiteSpace: 'pre-wrap',
                            maxHeight: 120,
                            overflowY: 'auto',
                          }}
                        >
                          {toolResults[name]}
                        </pre>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* 4. PILOT CONTROL */}
          {page === 'pilot' && (
            <div className="grid-2">
              <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <h2 className="card-title">Pilot Command Studio (Windows UI Automation)</h2>
                <div className="field">
                  Command (`open`, `click`, `type`, `press`, `scroll`, `wait`)
                  <div style={{ display: 'flex', gap: 8 }}>
                    <input
                      className="input"
                      value={pilotCmd}
                      onChange={(e) => setPilotCmd(e.target.value)}
                      placeholder='open "calculator" or click "Seven"'
                    />
                    <button
                      className="btn primary"
                      onClick={async () => {
                        const r = await runPilot(pilotCmd);
                        setPilotOut(r);
                        void refreshAll();
                      }}
                    >
                      <Play size={14} /> Execute
                    </button>
                  </div>
                </div>
                {pilotOut && <div className="list-item" style={{ color: '#7cffc3' }}>{pilotOut}</div>}

                <div>
                  <h2 className="card-title">Quick Launch Apps</h2>
                  <div className="chip-row">
                    {QUICK_APPS.map((appName) => (
                      <button
                        key={appName}
                        className="chip"
                        onClick={async () => {
                          const r = await runPilot(`open "${appName}"`);
                          setPilotOut(r);
                          void refreshAll();
                        }}
                      >
                        {appName}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <h2 className="card-title">
                  <span>Active Window Controls</span>
                  <button className="btn" onClick={async () => setControls(await fetchPilotControls())}>
                    <RefreshCw size={13} /> Scan Screen
                  </button>
                </h2>
                <div className="msg-list" style={{ maxHeight: 360 }}>
                  {controls.length === 0 && (
                    <div className="list-item">Click Scan Screen to list buttons and fields in the active Windows window.</div>
                  )}
                  {controls.map((c, idx) => (
                    <div key={idx} className="list-item">
                      <div>
                        <b style={{ color: 'var(--acc)' }}>{c.type}</b> — {c.name}
                      </div>
                      <button
                        className="btn"
                        style={{ padding: '3px 8px', fontSize: 11 }}
                        onClick={() => setPilotCmd(`click "${c.name}"`)}
                      >
                        Target
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* 5. MEMORY & REMINDERS */}
          {page === 'memory' && (
            <div className="grid-2">
              <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <h2 className="card-title">Local Memory ({memories.length})</h2>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.6fr auto', gap: 8 }}>
                  <input className="input" placeholder="Key (e.g. city)" value={memKey} onChange={(e) => setMemKey(e.target.value)} />
                  <input className="input" placeholder="Value" value={memVal} onChange={(e) => setMemVal(e.target.value)} />
                  <button
                    className="btn primary"
                    onClick={async () => {
                      if (!memKey.trim() || !memVal.trim()) return;
                      await addMemory(memKey, memVal);
                      setMemKey('');
                      setMemVal('');
                      void refreshAll();
                    }}
                  >
                    <Plus size={14} /> Save
                  </button>
                </div>
                <div className="msg-list" style={{ maxHeight: 360 }}>
                  {memories.length === 0 && <div className="list-item">No saved memories yet.</div>}
                  {memories.map((m) => (
                    <div key={m.id} className="list-item">
                      <div>
                        <b style={{ color: 'var(--acc)' }}>{m.key}</b>: {m.value}
                      </div>
                      <button
                        className="btn danger"
                        style={{ padding: '4px 8px' }}
                        onClick={async () => {
                          await deleteMemory(m.key);
                          void refreshAll();
                        }}
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <h2 className="card-title">Reminders ({reminders.length})</h2>
                <div style={{ display: 'grid', gridTemplateColumns: '1.8fr 80px auto', gap: 8 }}>
                  <input className="input" placeholder="Reminder text" value={remText} onChange={(e) => setRemText(e.target.value)} />
                  <input className="input" type="number" min={1} value={remMins} onChange={(e) => setRemMins(e.target.value)} />
                  <button
                    className="btn primary"
                    onClick={async () => {
                      if (!remText.trim()) return;
                      await addReminder(remText, Number(remMins) || 10);
                      setRemText('');
                      void refreshAll();
                    }}
                  >
                    <Plus size={14} /> Add
                  </button>
                </div>
                <div className="msg-list" style={{ maxHeight: 360 }}>
                  {reminders.length === 0 && <div className="list-item">No active reminders.</div>}
                  {reminders.map((r) => (
                    <div key={r.id} className="list-item">
                      <div>
                        <div>{r.text}</div>
                        <small style={{ color: 'var(--muted)' }}>{r.due_at}</small>
                      </div>
                      <button
                        className="btn"
                        style={{ padding: '4px 8px' }}
                        onClick={async () => {
                          await completeReminder(r.id);
                          void refreshAll();
                        }}
                      >
                        <CheckCircle2 size={13} /> Done
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* 6. SYSTEM DASHBOARD */}
          {page === 'dashboard' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              <div className="grid-4">
                <div className="stat-box">
                  <div className="stat-label">CPU Load</div>
                  <div className="stat-val">{health ? `${health.system.cpu_percent}%` : '—'}</div>
                  <div className="meter"><div style={{ width: `${health?.system.cpu_percent || 0}%` }} /></div>
                </div>
                <div className="stat-box">
                  <div className="stat-label">Memory ({health ? `${health.system.ram_used_gb}/${health.system.ram_total_gb} GB` : '—'})</div>
                  <div className="stat-val">{health ? `${health.system.ram_percent}%` : '—'}</div>
                  <div className="meter"><div style={{ width: `${health?.system.ram_percent || 0}%` }} /></div>
                </div>
                <div className="stat-box">
                  <div className="stat-label">Disk Usage</div>
                  <div className="stat-val">{health ? `${health.system.disk_percent}%` : '—'}</div>
                  <div className="meter"><div style={{ width: `${health?.system.disk_percent || 0}%` }} /></div>
                </div>
                <div className="stat-box">
                  <div className="stat-label">Last Latency</div>
                  <div className="stat-val">{health?.last?.latency_ms ? `${health.last.latency_ms}ms` : '—'}</div>
                  <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 8 }}>
                    {health?.last?.provider || 'idle'} · {health?.last?.model || '—'}
                  </div>
                </div>
              </div>

              <div className="grid-2">
                <div className="card">
                  <h2 className="card-title">AI Failover Pipeline</h2>
                  <div className="pipeline">
                    {OPENROUTER_FREE.map((m, idx) => (
                      <div key={m} className="pipeline-step">
                        <span>{idx + 1}. OpenRouter · <b>{m}</b></span>
                        <span className={`pill ${health?.cloud_ready ? 'ok' : 'warn'}`}>
                          {health?.cloud_ready ? 'ready' : 'needs key'}
                        </span>
                      </div>
                    ))}
                    <div className="pipeline-step">
                      <span>5. Local Ollama · <b>{health?.local_model || 'qwen3-vl:2b-instruct'}</b></span>
                      <span className={`pill ${health?.ollama_ok ? 'ok' : 'warn'}`}>
                        {health?.ollama_ok ? 'online' : 'offline'}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="card">
                  <h2 className="card-title">Installed Ollama Models ({health?.ollama_models.length || 0})</h2>
                  <div className="pipeline">
                    {(health?.ollama_models || []).map((m) => (
                      <div key={m} className="pipeline-step">
                        <b>{m}</b>
                        <span className="pill ok">ready</span>
                      </div>
                    ))}
                    {(!health || health.ollama_models.length === 0) && (
                      <div className="list-item">Ollama not detected on http://127.0.0.1:11434</div>
                    )}
                  </div>
                </div>
              </div>

              <div className="card">
                <h2 className="card-title">Recent Action Audit Log ({actions.length})</h2>
                <div className="msg-list" style={{ maxHeight: 240 }}>
                  {actions.length === 0 && <div className="list-item">No actions logged yet.</div>}
                  {actions.map((a) => (
                    <div key={a.id} className="list-item">
                      <div>
                        <b style={{ color: 'var(--acc)' }}>{a.tool}</b> — {a.result}
                      </div>
                      <small style={{ color: 'var(--muted)', whiteSpace: 'nowrap' }}>
                        {new Date(a.ts * 1000).toLocaleTimeString()}
                      </small>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* 7. SETTINGS */}
          {page === 'settings' && (
            <div className="grid-2">
              <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <h2 className="card-title">AI Provider & Keys</h2>
                <label className="field">
                  Primary Provider
                  <select
                    className="select"
                    value={form.MIKE_PROVIDER || 'openrouter'}
                    onChange={(e) => setForm((f) => ({ ...f, MIKE_PROVIDER: e.target.value }))}
                  >
                    {(settingsData?.providers || ['openrouter', 'ollama']).map((p) => (
                      <option key={p} value={p}>{p}</option>
                    ))}
                  </select>
                </label>
                <label className="field">
                  OpenRouter API Key ({settingsData?.keys_masked?.OPENROUTER_API_KEY || 'not set'})
                  <input
                    className="input"
                    type="password"
                    placeholder="sk-or-v1-..."
                    value={form.OPENROUTER_API_KEY || ''}
                    onChange={(e) => setForm((f) => ({ ...f, OPENROUTER_API_KEY: e.target.value }))}
                  />
                </label>
                <label className="field">
                  Cloud Model (Free Failover Active)
                  <input
                    className="input"
                    value={form.MIKE_MODEL || ''}
                    onChange={(e) => setForm((f) => ({ ...f, MIKE_MODEL: e.target.value }))}
                  />
                </label>
                <div className="chip-row">
                  {OPENROUTER_FREE.map((m) => (
                    <button key={m} className="chip" onClick={() => setForm((f) => ({ ...f, MIKE_MODEL: m }))}>
                      {m.split('/')[1]}
                    </button>
                  ))}
                </div>
                <label className="field">
                  Local Ollama Model (Chat + Vision)
                  <input
                    className="input"
                    value={form.MIKE_LOCAL_MODEL || ''}
                    onChange={(e) =>
                      setForm((f) => ({
                        ...f,
                        MIKE_LOCAL_MODEL: e.target.value,
                        MIKE_VISION_MODEL: e.target.value,
                      }))
                    }
                  />
                </label>
              </div>

              <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <h2 className="card-title">Personalization & Theme</h2>
                <div className="field">
                  <span>Accent Color</span>
                  <div className="swatches">
                    {ACCENTS.map((a) => (
                      <button
                        key={a.id}
                        className={`swatch ${accent === a.hex ? 'active' : ''}`}
                        style={{ background: a.hex }}
                        title={a.label}
                        onClick={() => setAccent(a.hex)}
                      />
                    ))}
                  </div>
                </div>
                <label className="field">
                  Creator Name
                  <input
                    className="input"
                    value={form.MIKE_CREATOR || 'Sayan'}
                    onChange={(e) => setForm((f) => ({ ...f, MIKE_CREATOR: e.target.value }))}
                  />
                </label>
                <label className="field">
                  How Mike Addresses You
                  <input
                    className="input"
                    value={form.MIKE_CALL_ME || 'sir'}
                    onChange={(e) => setForm((f) => ({ ...f, MIKE_CALL_ME: e.target.value }))}
                  />
                </label>
                <label className="field">
                  Home City (Weather)
                  <input
                    className="input"
                    value={form.MIKE_HOME_CITY || ''}
                    onChange={(e) => setForm((f) => ({ ...f, MIKE_HOME_CITY: e.target.value }))}
                  />
                </label>
                <label className="field">
                  Voice FX Amount (0 = clean, 1 = deep metallic)
                  <input
                    className="input"
                    type="number"
                    step="0.1"
                    min="0"
                    max="2"
                    value={form.MIKE_VOICE_FX || '1.0'}
                    onChange={(e) => setForm((f) => ({ ...f, MIKE_VOICE_FX: e.target.value }))}
                  />
                </label>
                <button
                  className="btn primary"
                  style={{ justifyContent: 'center', padding: 11 }}
                  onClick={async () => {
                    await saveSettings(form);
                    setSavedNotice('Settings saved! Config updated cleanly.');
                    void refreshAll();
                    const fresh = await fetchSettings();
                    setSettingsData(fresh);
                    setForm({ ...fresh.values });
                  }}
                >
                  Save All Settings
                </button>
                {savedNotice && <div style={{ fontSize: 12, color: '#7cffc3' }}>{savedNotice}</div>}
                <div style={{ marginTop: 'auto', fontSize: 11, color: 'var(--muted)' }}>
                  Mike v1.0.0 · Copyright (c) 2026 Sayan. All Rights Reserved.
                  <br />
                  Config: {settingsData?.config_file || '~/.mike/config.env'}
                </div>
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
