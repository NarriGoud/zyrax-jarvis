import React, { useState, useEffect, useRef } from 'react';
import {
  Activity,
  ArrowDown,
  BookOpen,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  Edit3,
  Globe,
  MessageSquare,
  Moon,
  MoreHorizontal,
  PanelLeft,
  PanelRight,
  Plus,
  Radio,
  Search,
  Settings,
  Share2,
  ShieldAlert,
  Sparkles,
  Sun,
  Terminal as TerminalIcon,
  Trash2,
  X
} from 'lucide-react';
import {
  COMPOSER_COMMANDS,
  COMPOSER_MENTIONS,
  MODEL_OPTIONS
} from './constants/index.js';
import { WaveformIcon } from './icons/CustomIcons.jsx';
import { FormattedMessage, highlightSearchText } from './components/chat/FormattedMessage.jsx';
import { ToolCallCard } from './components/chat/ToolCallCard.jsx';
import { ChainOfThoughtGroup } from './components/chat/ChainOfThoughtGroup.jsx';
import { JarvisVoiceOrb } from './components/voice/JarvisVoiceOrb.jsx';
import { ActiveVoicePipelineBar } from './components/voice/ActiveVoicePipelineBar.jsx';
import {
  Composer,
  ComposerAgentSelector,
  ComposerApprovalSelector,
  ComposerAttach,
  ComposerAttachments,
  ComposerInput,
  ComposerMic,
  ComposerModelSelector,
  ComposerStop,
  ComposerSubmit,
  ComposerTriggerMenu
} from './components/composer/Composer.jsx';
import { PreviewPanel } from './components/preview/PreviewPanel.jsx';
import { ContextMemoryView } from './components/views/ContextMemoryView.jsx';
import { SystemTelemetryView } from './components/views/SystemTelemetryView.jsx';
import { SettingsModal } from './components/modals/SettingsModal.jsx';
import { usePiAgentRuntime } from './hooks/usePiAgentRuntime.js';
import { API_BASE_URL, WS_BASE_URL } from './config/runtime.js';

export default function App() {
  const [prompt, setPrompt] = useState('');
  const [themeMode, setThemeMode] = useState('dark');
  const [systemPrefersDark, setSystemPrefersDark] = useState(true);

  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return;
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    setSystemPrefersDark(mq.matches);
    const handler = (e) => setSystemPrefersDark(e.matches);
    mq.addEventListener('change', handler);
    return () => mq.removeEventListener('change', handler);
  }, []);

  const darkMode = themeMode === 'dark' ? true : themeMode === 'light' ? false : systemPrefersDark;

  const [activeNav, setActiveNav] = useState(() => {
    try {
      return localStorage.getItem('zyrax.activeNav') || 'workspace';
    } catch {
      return 'workspace';
    }
  });
  useEffect(() => {
    try {
      localStorage.setItem('zyrax.activeNav', activeNav);
    } catch {
      // ignore storage errors
    }
  }, [activeNav]);
  const [leftSidebarOpen, setLeftSidebarOpen] = useState(() => (typeof window !== 'undefined' ? window.innerWidth >= 1024 : true));
  const [rightPanelOpen, setRightPanelOpen] = useState(false);
  const [rightPanelTab, setRightPanelTab] = useState('browser');
  const [browserDisplayMode, setBrowserDisplayMode] = useState('iframe');
  const [rightPanelWidth, setRightPanelWidth] = useState(680);
  const [playwrightStreamFrame, setPlaywrightStreamFrame] = useState(null);
  const playwrightBlobUrlRef = useRef(null);
  const isResizingRef = useRef(false);

  const [headerMenuOpen, setHeaderMenuOpen] = useState(false);
  const headerMenuRef = useRef(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState('general');
  const [shareModalOpen, setShareModalOpen] = useState(false);
  const [copiedShare, setCopiedShare] = useState(false);
  const [copiedMessageId, setCopiedMessageId] = useState(null);

  const handleCopyResponse = async (msgId, content) => {
    if (!content) return;
    try {
      await navigator.clipboard?.writeText(content);
      setCopiedMessageId(msgId);
      setTimeout(() => {
        setCopiedMessageId((prev) => (prev === msgId ? null : prev));
      }, 1500);
    } catch {
      // Clipboard unavailable; fail silently without crashing chat
    }
  };

  const handleEditUserMessage = (content) => {
    if (typeof content !== 'string') return;
    setPrompt(content);
    requestAnimationFrame(() => {
      const el = document.querySelector('textarea[aria-label="Prompt"]');
      if (el) {
        el.focus();
        const len = content.length;
        el.setSelectionRange(len, len);
      }
    });
  };

  const [sessions, setSessions] = useState(() => {
    try {
      const raw = localStorage.getItem('zyrax.sessions');
      return raw ? JSON.parse(raw) : [];
    } catch {
      return [];
    }
  });
  const [activeSessionId, setActiveSessionId] = useState(() => {
    try {
      return localStorage.getItem('zyrax.activeSessionId') || null;
    } catch {
      return null;
    }
  });
  const [visibleSessionCount, setVisibleSessionCount] = useState(10);

  useEffect(() => {
    try {
      localStorage.setItem('zyrax.sessions', JSON.stringify(sessions));
    } catch {
      // ignore storage quota errors
    }
  }, [sessions]);

  useEffect(() => {
    try {
      if (activeSessionId) localStorage.setItem('zyrax.activeSessionId', activeSessionId);
      else localStorage.removeItem('zyrax.activeSessionId');
    } catch {
      // ignore
    }
  }, [activeSessionId]);
  const [backendStatus, setBackendStatus] = useState('connecting');
  const {
    checkHealth,
    getSystemStatus,
    getAppSettings,
    patchAppSettings,
    getPiMcp,
    getPiModels,
    getMemories,
    listSessions,
    createSession,
    deleteSession,
    resumeSession,
    sendPrompt,
    approveTool,
    abortRun
  } = usePiAgentRuntime();
  const [systemMetrics, setSystemMetrics] = useState(undefined);

  const persistSetting = (section, key, value, setter, prevValue) => {
    setter(value);
    patchAppSettings({ [section]: { [key]: value } }).catch(() => {
      setter(prevValue);
    });
  };
  const [sessionSearch, setSessionSearch] = useState('');
  const [editingSessionId, setEditingSessionId] = useState(null);
  const [editingTitle, setEditingTitle] = useState('');

  const [inChatSearchOpen, setInChatSearchOpen] = useState(false);
  const [inChatSearchQuery, setInChatSearchQuery] = useState('');
  const [activeMatchIdx, setActiveMatchIdx] = useState(0);
  const searchInputRef = useRef(null);

  const [responseWidth, setResponseWidth] = useState('standard');
  const [sendWithEnter, setSendWithEnter] = useState(true);
  const [showThinking, setShowThinking] = useState(false);
  const [showCostPerMessage, setShowCostPerMessage] = useState(true);

  const [selectedModel, setSelectedModel] = useState({
    id: 'gemini-2.5-flash',
    name: 'gemini-2.5-flash',
    provider: 'GOOGLE',
    icon: Sparkles
  });
  const [piModels, setPiModels] = useState([]);
  const [selectedEffort, setSelectedEffort] = useState('Medium');
  const [webSearchEnabled, setWebSearchEnabled] = useState(true);
  const [memoryEnabled, setMemoryEnabled] = useState(true);
  const [approvalMode, setApprovalMode] = useState('ask');

  const [voiceStage, setVoiceStage] = useState('idle');
  const [liveTranscript, setLiveTranscript] = useState('');
  const [whisperModel, setWhisperModel] = useState('whisper-large-v3-turbo');
  const [piperVoice, setPiperVoice] = useState('piper-en_GB-alan-medium');
  const [wakeWordEnabled, setWakeWordEnabled] = useState(true);
  const [autoSpeak, setAutoSpeak] = useState(true);
  const voiceTimerRef = useRef(null);

  const [systemServices, setSystemServices] = useState([
    { id: 'srv-pipecat', name: 'Pipecat Audio Pipeline', endpoint: 'ws://127.0.0.1:8765', status: 'offline', memoryMb: 0 },
    { id: 'srv-whisper', name: 'Whisper STT Engine (CUDA)', endpoint: 'http://127.0.0.1:8001/v1', status: 'offline', memoryMb: 0 },
    { id: 'srv-piper', name: 'Piper Neural TTS Daemon', endpoint: 'http://127.0.0.1:8002/tts', status: 'offline', memoryMb: 0 },
    { id: 'srv-pi', name: 'Pi Coding Agent Runtime', endpoint: 'unix:///tmp/pi-agent.sock', status: 'offline', memoryMb: 0 },
    { id: 'srv-ollama', name: 'Ollama Local Inference', endpoint: 'http://127.0.0.1:11434', status: 'offline', memoryMb: 0 }
  ]);

  const [mcpServers, setMcpServers] = useState([
    { id: 'mcp-fs', name: 'Filesystem', command: 'npx @mcp/server-filesystem ./src', tools: 6, enabled: true },
    { id: 'mcp-gh', name: 'GitHub', command: 'npx @mcp/server-github', tools: 12, enabled: true }
  ]);
  const [enabledModelIds, setEnabledModelIds] = useState(MODEL_OPTIONS.map((m) => m.id));
  const [providers, setProviders] = useState([
    { id: 'prov-anth', name: 'Anthropic', apiKey: 'sk-ant-api03-••••••••••••••••', status: 'Connected' },
    { id: 'prov-oai', name: 'OpenAI', apiKey: 'sk-proj-••••••••••••••••••••', status: 'Connected' }
  ]);
  const [agents] = useState([
    { id: 'ag-fullstack', name: 'Jarvis Full-Stack Engineer', description: 'Reads/edits files, runs terminal tests, and inspects local browser routes.' },
    { id: 'ag-reviewer', name: 'Security & Auth Auditor', description: 'Focuses on middleware, token rotation, and read-only code audits.' }
  ]);
  const [activeAgentId, setActiveAgentId] = useState('ag-fullstack');
  const [skills, setSkills] = useState([
    { id: 'sk-1', name: 'explain', description: 'Explain selected file or logic', enabled: true },
    { id: 'sk-2', name: 'test', description: 'Run unit & integration tests', enabled: true },
    { id: 'sk-3', name: 'browse', description: 'Inspect route in Browser Preview', enabled: true },
    { id: 'sk-4', name: 'audit', description: 'Audit session cookies & auth rules', enabled: true }
  ]);
  const [subAgents, setSubAgents] = useState([
    { id: 'sub-1', name: 'Codebase Explorer', role: 'Fast AST & ripgrep context lookup', enabled: true },
    { id: 'sub-2', name: 'Test Runner Worker', role: 'Executes Vitest/Playwright suites in sandbox', enabled: true }
  ]);
  const [toolPermissions, setToolPermissions] = useState({
    'filesystem.read': 'allow',
    'filesystem.write': 'ask',
    'terminal.exec': 'ask',
    'browser.navigate': 'allow'
  });
  const [memories, setMemories] = useState([
    { id: 'mem-1', text: 'Always use HttpOnly cookies with 30s grace rotation in auth.ts.', category: 'Auth & Security', updatedAt: '2h ago' },
    { id: 'mem-2', text: 'Prefer Tailwind dark neutral palette (#121214 / #1c1c1e) for desktop HUD views.', category: 'Preferences', updatedAt: '1d ago' },
    { id: 'mem-3', text: 'Backend runs Pipecat (Whisper + Piper) bridged to Pi Coding Agent Runtime.', category: 'Architecture', updatedAt: '3d ago' }
  ]);
  const [connectors, setConnectors] = useState([
    { id: 'conn-1', name: 'Local Git Repository', description: 'Branch & commit telemetry', connected: true },
    { id: 'conn-2', name: 'Tailscale Mesh', description: 'Secure companion device bridge', connected: true }
  ]);

  const [browserUrl, setBrowserUrl] = useState('http://localhost:3000/dashboard');
  const [browserInput, setBrowserInput] = useState('http://localhost:3000/dashboard');
  const [terminalLogs, setTerminalLogs] = useState([]);
  const [terminalCmd, setTerminalCmd] = useState('');

  const streamIntervalRef = useRef(null);
  const messagesEndRef = useRef(null);
  const scrollContainerRef = useRef(null);
  const isNearBottomRef = useRef(true);
  const lastScrollTopRef = useRef(0);
  const [showScrollToBottom, setShowScrollToBottom] = useState(false);

  const [piAgents, setPiAgents] = useState([]);

  const refreshPiAgents = async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/settings/pi/agents`);
      if (!res.ok) return;
      const data = await res.json();
      if (Array.isArray(data.agents)) {
        setPiAgents(data.agents);
      }
    } catch {
      // Ignore transient network errors
    }
  };

  useEffect(() => {
    refreshPiAgents();
  }, [settingsOpen]);

  const handleSelectAgent = (agentId) => {
    if (!activeSession) return;
    const targetId = activeSession.id;
    setSessions((prev) =>
      prev.map((s) => (s.id === targetId ? { ...s, agentId: agentId || '' } : s))
    );
    if (!agentId) return;
    const ag = piAgents.find((a) => a.id === agentId);
    if (!ag) return;
    if (ag.model) {
      const matched = availableModels.find(
        (m) => m.id === ag.model && (!ag.provider || m.provider === ag.provider)
      );
      if (matched) {
        setSelectedModel(matched);
      } else {
        setSelectedModel({
          id: ag.model,
          provider: ag.provider || selectedModel?.provider || '',
          name: ag.model,
          icon: selectedModel?.icon || Sparkles
        });
      }
    }
    if (ag.thinkingLevel) {
      setSelectedEffort(ag.thinkingLevel);
    }
  };

  const activeSession = sessions.find((s) => s.id === activeSessionId) || sessions[0];
  const availableModels = piModels.length > 0 ? piModels : [selectedModel];

  useEffect(() => {
    if (!headerMenuOpen) return;
    const onOutside = (e) => {
      if (headerMenuRef.current && !headerMenuRef.current.contains(e.target)) setHeaderMenuOpen(false);
    };
    document.addEventListener('mousedown', onOutside);
    return () => document.removeEventListener('mousedown', onOutside);
  }, [headerMenuOpen]);

  useEffect(() => {
    const onMove = (e) => {
      if (!isResizingRef.current) return;
      setRightPanelWidth(Math.max(320, Math.min(680, window.innerWidth - e.clientX)));
    };
    const onUp = () => {
      isResizingRef.current = false;
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    return () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
  }, []);

  useEffect(() => {
    const onKey = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'f' && activeNav === 'workspace') {
        e.preventDefault();
        setInChatSearchOpen(true);
        setTimeout(() => searchInputRef.current?.focus(), 40);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [activeNav]);

  const matchingMessageIds = React.useMemo(() => {
    const q = inChatSearchQuery.trim().toLowerCase();
    if (!q || !activeSession) return [];
    return activeSession.messages
      .filter((m) => {
        const inContent = (m.content || '').toLowerCase().includes(q);
        const inThoughts = (m.thoughts || []).some((t) => t.toLowerCase().includes(q));
        const inTools = (m.toolCalls || []).some(
          (tc) => (tc.title || '').toLowerCase().includes(q) || (tc.summary || '').toLowerCase().includes(q)
        );
        return inContent || inThoughts || inTools;
      })
      .map((m) => m.id);
  }, [activeSession, inChatSearchQuery]);

  useEffect(() => {
    setActiveMatchIdx(0);
  }, [inChatSearchQuery, activeSessionId]);

  const focusedMatchMessageId =
    matchingMessageIds.length > 0 ? matchingMessageIds[activeMatchIdx % matchingMessageIds.length] : null;

  useEffect(() => {
    if (!focusedMatchMessageId) return;
    document.getElementById(`msg-${focusedMatchMessageId}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }, [focusedMatchMessageId, activeMatchIdx]);

  const handleMessagesScroll = () => {
    const el = scrollContainerRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    const nearBottom = distanceFromBottom <= 80;
    if (el.scrollTop < lastScrollTopRef.current && !nearBottom) {
      isNearBottomRef.current = false;
    } else if (nearBottom) {
      isNearBottomRef.current = true;
    }
    lastScrollTopRef.current = el.scrollTop;
    setShowScrollToBottom(!isNearBottomRef.current);
  };

  const scrollToBottom = (behavior = 'smooth') => {
    isNearBottomRef.current = true;
    setShowScrollToBottom(false);
    messagesEndRef.current?.scrollIntoView({ behavior });
  };

  useEffect(() => {
    isNearBottomRef.current = true;
    setShowScrollToBottom(false);
    lastScrollTopRef.current = 0;
    if (!inChatSearchQuery) {
      messagesEndRef.current?.scrollIntoView({ behavior: 'auto' });
    }
  }, [activeSessionId]);

  const activeMessages = activeSession?.messages || [];
  const lastMessage = activeMessages[activeMessages.length - 1];

  useEffect(() => {
    if (inChatSearchQuery || !isNearBottomRef.current) return;
    messagesEndRef.current?.scrollIntoView({ behavior: 'auto' });
  }, [
    activeMessages.length,
    lastMessage?.content?.length,
    lastMessage?.thoughts?.length,
    lastMessage?.toolCalls?.length,
    lastMessage?.isStreaming,
    inChatSearchQuery,
  ]);

  const getGreeting = () => {
    const hr = new Date().getHours();
    if (hr < 12) return 'Good morning';
    if (hr < 18) return 'Good afternoon';
    return 'Good evening';
  };

  useEffect(() => {
    let cancelled = false;
    getAppSettings()
      .then((cfg) => {
        if (cancelled || !cfg) return;
        const g = cfg.general || {};
        const v = cfg.voice_audio || {};
        if (g.theme) setThemeMode(g.theme);
        if (g.response_width) setResponseWidth(g.response_width);
        if (typeof g.send_with_enter === 'boolean') setSendWithEnter(g.send_with_enter);
        if (typeof g.show_thinking === 'boolean') setShowThinking(g.show_thinking);
        if (typeof g.show_cost_per_message === 'boolean') setShowCostPerMessage(g.show_cost_per_message);
        if (typeof v.auto_speak === 'boolean') setAutoSpeak(v.auto_speak);
        if (typeof v.voice_activation === 'boolean') setWakeWordEnabled(v.voice_activation);
        if (typeof v.speech_speed === 'number') setTtsSpeed(v.speech_speed);
        if (v.stt_model) setWhisperModel(v.stt_model);
        if (v.tts_voice) setPiperVoice(v.tts_voice);
      })
      .catch(() => {});
    getPiMcp()
      .then((res) => {
        if (cancelled || !Array.isArray(res?.servers)) return;
        setMcpServers(
          res.servers.map((srv) => ({
            id: srv.name,
            name: srv.name,
            transport: srv.type || 'stdio',
            enabled: srv.enabled ?? true,
            tools: 0,
            description: srv.description || ''
          }))
        );
      })
      .catch(() => {});
    getPiModels()
      .then((res) => {
        if (cancelled || !Array.isArray(res?.models)) return;
        const mapped = res.models.map((m) => ({
          id: m.id,
          name: m.name || m.id,
          provider: (m.provider || 'pi').toUpperCase(),
          contextWindow: m.context_window || null,
          icon: Sparkles
        }));
        if (mapped.length > 0) {
          setPiModels(mapped);
          const def = mapped.find((m) => m.id === res.default_model) || mapped[0];
          setSelectedModel(def);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [getAppSettings, getPiMcp, getPiModels]);

  useEffect(() => {
    if (!rightPanelOpen || rightPanelTab !== 'browser' || browserDisplayMode !== 'playwright') {
      if (playwrightBlobUrlRef.current) {
        URL.revokeObjectURL(playwrightBlobUrlRef.current);
        playwrightBlobUrlRef.current = null;
      }
      setPlaywrightStreamFrame(null);
      return;
    }

    let cancelled = false;
    let ws = null;
    let reconnectTimer = null;

    const connect = () => {
      if (cancelled) return;
      try {
        ws = new WebSocket(`${WS_BASE_URL}/ws/browser`);
        ws.binaryType = 'blob';
        ws.onmessage = (event) => {
          if (cancelled) return;
          if (event.data instanceof Blob) {
            const nextUrl = URL.createObjectURL(new Blob([event.data], { type: 'image/jpeg' }));
            if (playwrightBlobUrlRef.current) {
              URL.revokeObjectURL(playwrightBlobUrlRef.current);
            }
            playwrightBlobUrlRef.current = nextUrl;
            setPlaywrightStreamFrame(nextUrl);
          } else if (typeof event.data === 'string') {
            try {
              const msg = JSON.parse(event.data);
              if ((msg.type === 'status' || msg.type === 'navigation') && msg.url) {
                setBrowserUrl(msg.url);
                setBrowserInput(msg.url);
              }
            } catch {
              // ignore non-JSON
            }
          }
        };
        ws.onclose = () => {
          if (!cancelled) {
            reconnectTimer = setTimeout(connect, 3000);
          }
        };
        ws.onerror = () => {
          ws?.close();
        };
      } catch {
        if (!cancelled) {
          reconnectTimer = setTimeout(connect, 3000);
        }
      }
    };

    fetch(`${API_BASE_URL}/browser/start`, { method: 'POST' })
      .then((res) => {
        if (!cancelled && res.ok) {
          connect();
        }
      })
      .catch(() => {
        // Backend unavailable
      });
    return () => {
      cancelled = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (ws) ws.close();
      if (playwrightBlobUrlRef.current) {
        URL.revokeObjectURL(playwrightBlobUrlRef.current);
        playwrightBlobUrlRef.current = null;
      }
      setPlaywrightStreamFrame(null);
    };
  }, [rightPanelOpen, rightPanelTab, browserDisplayMode]);

  useEffect(() => {
    if (activeNav !== 'context') return;
    getMemories()
      .then((res) => {
        if (Array.isArray(res?.memories)) {
          setMemories(res.memories);
        }
      })
      .catch(() => {});
  }, [activeNav, getMemories]);

  useEffect(() => {
    if (activeNav !== 'system') return;
    let cancelled = false;
    const fetchTelemetry = async () => {
      try {
        const data = await getSystemStatus();
        if (cancelled || !data) return;
        const c = data.computer || {};
        const o = data.os || {};
        setSystemMetrics({
          cpuPercent: c.cpu_percent ?? 0,
          cpuModel: '—',
          cpuThreads: c.cpu_threads ? `${c.cpu_threads} Threads` : '—',
          ramUsedGb: c.ram_used_gb ?? 0,
          ramTotalGb: c.ram_total_gb ?? 0,
          ramSpec: c.ram_percent != null ? `${c.ram_percent}% used` : '—',
          gpuPercent: c.gpu_percent ?? 0,
          vramUsedGb: c.gpu_mem_used_gb ?? 0,
          vramTotalGb: c.gpu_mem_total_gb ?? 0,
          gpuSpec: c.gpu_name || '—',
          diskUsedGb: c.disk_used_gb ?? 0,
          diskTotalGb: c.disk_total_gb ?? 0,
          diskSpec: c.disk_available_gb != null ? `${c.disk_available_gb} GB free` : '—',
          audioLatencyMs: 0,
          jarvisRssMb: 0,
          piHeapMb: 0,
          vectorIndexMb: 0,
          osName: o.version || o.name || '—',
          kernelArch: o.arch ? `${o.kernel || ''} (${o.arch})`.trim() : '—',
          hostname: o.hostname || '—',
          gpuDriver: c.gpu_driver || '—',
          uptime: c.uptime || '—'
        });
        if (Array.isArray(data.services)) {
          setSystemServices(data.services);
        }
      } catch {
        // Leave existing metrics or defaults if backend is unavailable
      }
    };
    fetchTelemetry();
    const timer = setInterval(fetchTelemetry, 5000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [activeNav, getSystemStatus]);

  useEffect(() => {
    let cancelled = false;
    const syncBackend = async () => {
      try {
        await checkHealth();
        if (cancelled) return;
        setBackendStatus('connected');
        const data = await listSessions();
        if (cancelled) return;
        const persisted = Array.isArray(data?.persisted) ? data.persisted : [];
        const serverIds = persisted.length > 0 ? persisted.map((p) => p.session_id) : Object.keys(data?.sessions || {});
        if (serverIds.length > 0) {
          setSessions((prev) => {
            const byId = new Map(prev.map((s) => [s.id, s]));
            return serverIds.map((id) => {
              const pMeta = persisted.find((p) => p.session_id === id);
              const existing = byId.get(id);
              return (
                existing || {
                  id,
                  title: pMeta?.title || id,
                  updatedAt: pMeta?.active ? 'Live' : 'Saved',
                  previewMode: 'browser',
                  url: 'http://localhost:3000/dashboard',
                  messages: []
                }
              );
            });
          });
          setActiveSessionId((prev) => (prev && serverIds.includes(prev) ? prev : serverIds[0]));
        } else {
          const created = await createSession('sess-1');
          if (cancelled) return;
          const sid = created.session_id || 'sess-1';
          setSessions([
            {
              id: sid,
              title: 'New Agent Session',
              updatedAt: 'Just now',
              previewMode: 'browser',
              url: 'http://localhost:3000/dashboard',
              messages: []
            }
          ]);
          setActiveSessionId(sid);
        }
      } catch {
        if (!cancelled) setBackendStatus('disconnected');
      }
    };
    syncBackend();
    const timer = setInterval(async () => {
      try {
        await checkHealth();
        if (!cancelled) setBackendStatus('connected');
      } catch {
        if (!cancelled) setBackendStatus('disconnected');
      }
    }, 15000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [checkHealth, listSessions, createSession]);

  const handleNewSession = async (prefillAttachments = []) => {
    const newId = `sess-${Date.now()}`;
    try {
      await createSession(newId);
      setBackendStatus('connected');
    } catch {
      setBackendStatus('disconnected');
    }
    setSessions((prev) => [
      { id: newId, title: 'New Agent Session', updatedAt: 'Just now', previewMode: 'browser', url: 'http://localhost:3000/dashboard', prefillAttachments, messages: [] },
      ...prev
    ]);
    setActiveSessionId(newId);
    setActiveNav('workspace');
    setHeaderMenuOpen(false);
    if (typeof window !== 'undefined' && window.innerWidth < 1024) setLeftSidebarOpen(false);
  };

  const handleDeleteSession = async (e, id) => {
    e.stopPropagation();
    try {
      await deleteSession(id);
    } catch {
      // Ignore network errors on delete
    }
    setSessions((prev) => {
      const remaining = prev.filter((s) => s.id !== id);
      if (remaining.length === 0) {
        const fallbackId = `sess-${Date.now()}`;
        createSession(fallbackId).catch(() => {});
        const fallback = { id: fallbackId, title: 'New Agent Session', updatedAt: 'Just now', previewMode: 'browser', url: 'http://localhost:3000/dashboard', messages: [] };
        setActiveSessionId(fallback.id);
        return [fallback];
      }
      if (id === activeSessionId) setActiveSessionId(remaining[0].id);
      return remaining;
    });
  };

  const streamAssistantReply = (sessionId, assistantMsgId, fullReply, onDone) => {
    if (streamIntervalRef.current) clearInterval(streamIntervalRef.current);
    let cursor = 0;
    streamIntervalRef.current = setInterval(() => {
      cursor += 12;
      const slice = fullReply.slice(0, cursor);
      const done = cursor >= fullReply.length;

      setSessions((prev) =>
        prev.map((s) =>
          s.id === sessionId
            ? { ...s, messages: s.messages.map((m) => (m.id === assistantMsgId ? { ...m, content: slice, isStreaming: !done } : m)) }
            : s
        )
      );

      if (done) {
        clearInterval(streamIntervalRef.current);
        streamIntervalRef.current = null;
        onDone?.();
      }
    }, 28);
  };

  const runAgentTurn = async ({ text, attachments = [], viaVoice = false }) => {
    if (!activeSession) return false;
    const targetSessionId = activeSession.id;
    if (activeSession.messages?.some((m) => m.isStreaming)) {
      return false;
    }

    let uploadedMeta = [];
    const fileAttachments = attachments.filter((a) => a.file);
    if (fileAttachments.length > 0) {
      const formData = new FormData();
      formData.append('session_id', targetSessionId);
      fileAttachments.forEach((a) => formData.append('files', a.file, a.name || a.label));
      try {
        const uploadRes = await fetch(`${API_BASE_URL}/api/attachments/upload`, {
          method: 'POST',
          body: formData
        });
        if (!uploadRes.ok) {
          const errBody = await uploadRes.json().catch(() => ({}));
          throw new Error(errBody.detail || `Upload failed (HTTP ${uploadRes.status})`);
        }
        const uploadJson = await uploadRes.json();
        uploadedMeta = uploadJson.attachments || [];
      } catch (err) {
        if (typeof window !== 'undefined') {
          window.alert(err?.message || 'Failed to upload attachments');
        }
        return false;
      }
    }

    const attachmentIds = uploadedMeta.map((a) => a.id);
    const nowTime = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const userMsgId = `u-${Date.now()}`;
    const assistantMsgId = `a-${Date.now() + 1}`;
    const promptText = text || `Inspect attached context (${attachments.map((a) => a.name || a.label).join(', ')})`;

    const userMsg = {
      id: userMsgId,
      role: 'user',
      viaVoice,
      timestamp: nowTime,
      contextPills: attachments.filter((a) => !a.file).map((a) => a.label),
      attachments: uploadedMeta,
      content: promptText
    };

    const assistantMsg = {
      id: assistantMsgId,
      role: 'assistant',
      timestamp: nowTime,
      isStreaming: true,
      thoughtDuration: '',
      thoughts: [],
      pendingApproval: null,
      toolCalls: [],
      content: ''
    };

    setSessions((prev) =>
      prev.map((s) =>
        s.id === targetSessionId
          ? {
              ...s,
              title: s.messages.length === 0 ? promptText.slice(0, 32) : s.title,
              updatedAt: 'Just now',
              messages: [...s.messages, userMsg, assistantMsg]
            }
          : s
      )
    );

    return sendPrompt({
      sessionId: targetSessionId,
      prompt: promptText,
      attachments: attachmentIds,
      agentId: activeSession?.agentId || null,
      model: selectedModel,
      effort: selectedEffort,
      approvalMode,
      onThinkingDelta: (delta) => {
        setSessions((prev) =>
          prev.map((s) =>
            s.id === targetSessionId
              ? {
                  ...s,
                  messages: s.messages.map((m) => {
                    if (m.id !== assistantMsgId) return m;
                    const existing = m.thoughts || [];
                    const last = existing[existing.length - 1] || '';
                    const updated = existing.length === 0 ? [delta] : [...existing.slice(0, -1), last + delta];
                    return {
                      ...m,
                      thoughts: updated,
                      thinkingStartedAt: m.thinkingStartedAt || Date.now()
                    };
                  })
                }
              : s
          )
        );
      },
      onToolCall: (tool) => {
        if (!tool) return;
        setSessions((prev) =>
          prev.map((s) =>
            s.id === targetSessionId
              ? {
                  ...s,
                  messages: s.messages.map((m) => {
                    if (m.id !== assistantMsgId) return m;
                    const list = m.toolCalls || [];
                    const idx = list.findIndex((t) => t.id === tool.id);
                    const existing = idx >= 0 ? list[idx] : {};
                    const now = Date.now();
                    const normalized = {
                      id: tool.id || existing.id || `tc-${now}`,
                      type: 'tool',
                      name: tool.name || existing.name || 'tool',
                      title: tool.name || existing.title || 'tool',
                      status: tool.status || existing.status || 'running',
                      args: tool.args !== undefined ? tool.args : existing.args,
                      result: tool.result !== undefined ? tool.result : existing.result,
                      isError: tool.isError !== undefined ? tool.isError : existing.isError,
                      startedAt: existing.startedAt || now,
                      endedAt: tool.status === 'completed' || tool.status === 'error' ? now : existing.endedAt
                    };
                    const nextList = idx >= 0 ? list.map((t, i) => (i === idx ? normalized : t)) : [...list, normalized];
                    return { ...m, toolCalls: nextList };
                  })
                }
              : s
          )
        );
      },
      onApprovalRequired: (evt) => {
        if (!evt?.requestId) return;
        setSessions((prev) =>
          prev.map((s) =>
            s.id === targetSessionId
              ? {
                  ...s,
                  messages: s.messages.map((m) =>
                    m.id === assistantMsgId
                      ? {
                          ...m,
                          pendingApproval: {
                            requestId: evt.requestId,
                            sessionId: evt.sessionId || targetSessionId,
                            tool: evt.toolName || 'tool',
                            command: JSON.stringify(evt.args || {}, null, 2),
                            status: 'pending'
                          }
                        }
                      : m
                  )
                }
              : s
          )
        );
      },
      onTextDelta: (delta) => {
        setSessions((prev) =>
          prev.map((s) =>
            s.id === targetSessionId
              ? {
                  ...s,
                  messages: s.messages.map((m) =>
                    m.id === assistantMsgId ? { ...m, content: (m.content || '') + delta } : m
                  )
                }
              : s
          )
        );
      },
      onComplete: ({ aborted } = {}) => {
        setSessions((prev) =>
          prev.map((s) =>
            s.id === targetSessionId
              ? {
                  ...s,
                  messages: s.messages.map((m) =>
                    m.id === assistantMsgId
                      ? {
                          ...m,
                          isStreaming: false,
                          aborted: Boolean(aborted),
                          thoughtDuration:
                            m.thinkingStartedAt && !m.thoughtDuration
                              ? `${Math.max(1, Math.round((Date.now() - m.thinkingStartedAt) / 1000))} s`
                              : m.thoughtDuration,
                          content: aborted && !m.content ? '[Aborted]' : aborted ? `${m.content}\n\n[Aborted]` : m.content
                        }
                      : m
                  )
                }
              : s
          )
        );
      },
      onError: (err) => {
        setSessions((prev) =>
          prev.map((s) =>
            s.id === targetSessionId
              ? {
                  ...s,
                  messages: s.messages.map((m) =>
                    m.id === assistantMsgId
                      ? {
                          ...m,
                          isStreaming: false,
                          hasError: true,
                          content: `${m.content ? m.content + '\n\n' : ''}**Error:** ${err?.message || 'Request failed'}`
                        }
                      : m
                  )
                }
              : s
          )
        );
      }
    });
  };

  const handleApprovePendingTool = async (messageId) => {
    const targetSessionId = activeSession?.id;
    const msg = activeSession?.messages.find((m) => m.id === messageId);
    if (!targetSessionId || !msg?.pendingApproval?.requestId) return;
    const { requestId, sessionId } = msg.pendingApproval;
    try {
      await approveTool({ sessionId: sessionId || targetSessionId, requestId, approved: true });
      setSessions((prev) =>
        prev.map((s) =>
          s.id === targetSessionId
            ? { ...s, messages: s.messages.map((m) => (m.id === messageId ? { ...m, pendingApproval: null } : m)) }
            : s
        )
      );
    } catch (err) {
      if (typeof window !== 'undefined') window.alert(err?.message || 'Approval failed');
    }
  };

  const handleRejectPendingTool = async (messageId) => {
    const targetSessionId = activeSession?.id;
    const msg = activeSession?.messages.find((m) => m.id === messageId);
    if (!targetSessionId || !msg?.pendingApproval?.requestId) return;
    const { requestId, sessionId } = msg.pendingApproval;
    try {
      await approveTool({ sessionId: sessionId || targetSessionId, requestId, approved: false });
      setSessions((prev) =>
        prev.map((s) =>
          s.id === targetSessionId
            ? { ...s, messages: s.messages.map((m) => (m.id === messageId ? { ...m, pendingApproval: null } : m)) }
            : s
        )
      );
    } catch (err) {
      if (typeof window !== 'undefined') window.alert(err?.message || 'Rejection failed');
    }
  };

  const handleComposerStop = () => {
    if (!activeSession) return;
    abortRun(activeSession.id);
    setVoiceStage('idle');
    setSessions((prev) =>
      prev.map((s) =>
        s.id === activeSession?.id ? { ...s, messages: s.messages.map((m) => (m.isStreaming ? { ...m, isStreaming: false } : m)) } : s
      )
    );
  };

  const handleStartVoiceCapture = () => {
    setVoiceStage('idle');
    setLiveTranscript('');
  };

  const handleStopAndSendVoice = () => {
    setVoiceStage('idle');
    setLiveTranscript('');
  };

  const handleTerminalSubmit = (e) => {
    e.preventDefault();
    const cmd = terminalCmd.trim();
    if (!cmd) return;
    setTerminalCmd('');
    if (cmd === 'clear') {
      setTerminalLogs([]);
      return;
    }
    const replies = {
      help: 'Available commands: help, status, ls, pwd, clear',
      status: 'Pipecat: ONLINE | Whisper CUDA: READY | Piper TTS: READY | Pi Agent: IDLE',
      ls: 'src/  middleware.ts  package.json  vite.config.js',
      pwd: '/home/narendra/projects/jarvis-desktop-ui'
    };
    setTerminalLogs((prev) => [...prev, { type: 'command', text: `$ ${cmd}` }, { type: 'info', text: replies[cmd] || `Executed: ${cmd} (exit code 0)` }]);
  };

  const filteredSessions = sessions.filter((s) => s.title.toLowerCase().includes(sessionSearch.toLowerCase()));
  const isEmptyNewSession = !activeSession || activeSession.messages.length === 0;
  const maxChatWidth = responseWidth === 'wide' ? 'max-w-5xl' : 'max-w-3xl';

  return (
    <div className={`h-[100dvh] w-full flex overflow-hidden select-none sm:select-auto ${darkMode ? 'bg-[#121214] text-[#f4f4f5]' : 'bg-zinc-50 text-zinc-900'}`}>
      {leftSidebarOpen && <div onClick={() => setLeftSidebarOpen(false)} className="fixed inset-0 z-30 bg-black/60 backdrop-blur-xs lg:hidden" />}

      {/* Left Sidebar */}
      <aside
        onClick={() => headerMenuOpen && setHeaderMenuOpen(false)}
        className={`fixed lg:static inset-y-0 left-0 z-40 flex flex-col border-r transition-all duration-200 ease-out overflow-hidden ${
          leftSidebarOpen ? 'w-64 translate-x-0' : 'w-0 -translate-x-full lg:translate-x-0'
        } ${darkMode ? 'bg-[#141416] border-[#232328]' : 'bg-white border-zinc-200'}`}
      >
        <div className="w-64 h-full flex flex-col">
          <div className="h-14 px-3.5 flex items-center justify-between border-b border-[#232328] shrink-0">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-sky-500 to-indigo-600 flex items-center justify-center text-white shrink-0">
                <Radio className="w-4 h-4" />
              </div>
              <div className="min-w-0">
                <div className="text-xs font-semibold tracking-tight truncate">JARVIS</div>
                <div className="text-[10px] font-mono text-zinc-500 truncate">Pi Local Runtime</div>
              </div>
            </div>
            <button type="button" onClick={() => setLeftSidebarOpen(false)} className="lg:hidden p-1.5 rounded-lg text-zinc-400 hover:text-white hover:bg-[#222227]">
              <PanelLeft className="w-4 h-4" />
            </button>
          </div>

          <div className="p-3 space-y-2 shrink-0">
            <button
              type="button"
              onClick={() => handleNewSession()}
              className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-xl bg-[#5b9cf6] hover:bg-[#4b8ce8] text-[#121214] text-xs font-semibold transition-all"
            >
              <Plus className="w-4 h-4" />
              <span>New Agent Session</span>
            </button>

            <nav className="space-y-0.5 pt-1">
              {[
                { id: 'workspace', label: 'Workspace', icon: Sparkles },
                { id: 'context', label: 'Context & Memory', icon: BookOpen },
                { id: 'system', label: 'System', icon: Activity }
              ].map((nav) => {
                const Icon = nav.icon;
                const active = activeNav === nav.id;
                return (
                  <button
                    key={nav.id}
                    type="button"
                    onClick={() => {
                      setActiveNav(nav.id);
                      if (window.innerWidth < 1024) setLeftSidebarOpen(false);
                    }}
                    className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-medium transition-colors ${
                      active ? (darkMode ? 'bg-[#222227] text-white' : 'bg-zinc-100 text-zinc-950') : darkMode ? 'text-zinc-400 hover:text-zinc-200 hover:bg-[#1b1b1f]' : 'text-zinc-600 hover:bg-zinc-50'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5 shrink-0" />
                    <span>{nav.label}</span>
                  </button>
                );
              })}

              <button
                type="button"
                onClick={() => {
                  setSettingsTab('general');
                  setSettingsOpen(true);
                  if (window.innerWidth < 1024) setLeftSidebarOpen(false);
                }}
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-medium transition-colors ${
                  darkMode ? 'text-zinc-400 hover:text-zinc-200 hover:bg-[#1b1b1f]' : 'text-zinc-600 hover:bg-zinc-50'
                }`}
              >
                <Settings className="w-3.5 h-3.5 shrink-0" />
                <span>Settings</span>
              </button>
            </nav>
          </div>

          <div className="px-3 pt-2 pb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
            <span>Recent Sessions</span>
            <span>{sessions.length}</span>
          </div>

          <div className="px-3 pb-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-zinc-500" />
              <input
                type="text"
                value={sessionSearch}
                onChange={(e) => setSessionSearch(e.target.value)}
                placeholder="Filter sessions..."
                className={`w-full pl-8 pr-2.5 py-1.5 rounded-lg border text-xs outline-none ${
                  darkMode ? 'bg-[#101012] border-[#242429] text-zinc-200 placeholder-zinc-600' : 'bg-zinc-50 border-zinc-200 text-zinc-800'
                }`}
              />
            </div>
          </div>

          <div className="flex-1 overflow-y-auto px-2.5 space-y-1">
            {filteredSessions.slice(0, visibleSessionCount).map((sess) => {
              const active = sess.id === activeSessionId && activeNav === 'workspace';
              return (
                <div
                  key={sess.id}
                  onClick={() => {
                    setActiveSessionId(sess.id);
                    setActiveNav('workspace');
                    if (window.innerWidth < 1024) setLeftSidebarOpen(false);
                  }}
                  className={`group flex items-center justify-between gap-2 px-2.5 py-2 rounded-xl text-xs cursor-pointer transition-colors ${
                    active ? (darkMode ? 'bg-[#222227] text-white' : 'bg-zinc-100 text-zinc-950 font-medium') : darkMode ? 'text-zinc-400 hover:text-zinc-200 hover:bg-[#1a1a1e]' : 'text-zinc-600 hover:bg-zinc-50'
                  }`}
                >
                  <div className="flex items-center gap-2 min-w-0 flex-1">
                    <MessageSquare className="w-3.5 h-3.5 shrink-0 opacity-70" />
                    {editingSessionId === sess.id ? (
                      <input
                        autoFocus
                        value={editingTitle}
                        onClick={(e) => e.stopPropagation()}
                        onChange={(e) => setEditingTitle(e.target.value)}
                        onBlur={() => {
                          if (editingTitle.trim()) setSessions((prev) => prev.map((item) => (item.id === sess.id ? { ...item, title: editingTitle.trim() } : item)));
                          setEditingSessionId(null);
                        }}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') {
                            if (editingTitle.trim()) setSessions((prev) => prev.map((item) => (item.id === sess.id ? { ...item, title: editingTitle.trim() } : item)));
                            setEditingSessionId(null);
                          }
                        }}
                        className="w-full bg-[#121214] border border-[#5b9cf6] rounded px-1.5 py-0.5 text-xs text-white outline-none"
                      />
                    ) : (
                      <span className="truncate">{sess.title}</span>
                    )}
                  </div>

                  <div className="flex items-center gap-0.5 opacity-80 lg:opacity-0 lg:group-hover:opacity-100 transition-opacity shrink-0">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setEditingSessionId(sess.id);
                        setEditingTitle(sess.title);
                      }}
                      className="p-1 rounded hover:bg-zinc-700/50 text-zinc-400 hover:text-white"
                    >
                      <Edit3 className="w-3 h-3" />
                    </button>
                    <button type="button" onClick={(e) => handleDeleteSession(e, sess.id)} className="p-1 rounded hover:bg-rose-500/20 text-zinc-400 hover:text-rose-400">
                      <Trash2 className="w-3 h-3" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="p-3 border-t border-[#232328] flex items-center justify-between gap-2 shrink-0">
            <button
              type="button"
              onClick={() => {
                setSettingsTab('general');
                setSettingsOpen(true);
              }}
              className="flex items-center gap-2.5 min-w-0 text-left hover:opacity-90"
            >
              <div className="w-7 h-7 rounded-full bg-[#242429] text-[11px] font-semibold text-white flex items-center justify-center shrink-0">NR</div>
              <div className="min-w-0">
                <div className="text-xs font-medium truncate">Narendra</div>
                <div className="text-[10px] text-zinc-500 truncate">Local Workstation</div>
              </div>
            </button>

            <button
              type="button"
              onClick={() => setThemeMode(darkMode ? 'light' : 'dark')}
              className={`p-2 rounded-lg border transition-colors ${
                darkMode ? 'bg-[#1a1a1e] border-[#2a2a30] text-zinc-400 hover:text-white' : 'bg-zinc-100 border-zinc-200 text-zinc-600 hover:text-zinc-900'
              }`}
            >
              {darkMode ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
            </button>
          </div>
        </div>
      </aside>

      {/* Main Center Workspace */}
      <main className="flex-1 flex flex-col min-w-0 h-full relative">
        <header className={`h-14 px-3 sm:px-4 border-b flex items-center justify-between gap-2 shrink-0 ${darkMode ? 'bg-[#121214] border-[#232328]' : 'bg-white border-zinc-200'}`}>
          <div className="flex items-center gap-2 min-w-0 flex-1">
            <button
              type="button"
              onClick={() => {
                setHeaderMenuOpen(false);
                setLeftSidebarOpen((prev) => !prev);
              }}
              className={`p-2 rounded-xl border transition-colors active:scale-95 shrink-0 ${
                darkMode ? 'bg-[#1a1a1e] border-[#2a2a30] text-zinc-300 hover:text-white' : 'bg-zinc-100 border-zinc-200 text-zinc-700'
              }`}
            >
              <PanelLeft className="w-4 h-4" />
            </button>

            <h1 className="text-xs sm:text-sm font-semibold truncate">
              {activeNav === 'context' ? 'Context & Memory' : activeNav === 'system' ? 'System & Jarvis Telemetry' : activeSession?.title || 'New Agent Session'}
            </h1>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            {activeNav === 'workspace' && (
              <button
                type="button"
                onClick={() => {
                  setInChatSearchOpen((prev) => !prev);
                  setTimeout(() => searchInputRef.current?.focus(), 40);
                }}
                className={`p-2 rounded-xl border transition-colors ${
                  inChatSearchOpen
                    ? 'bg-[#5b9cf6]/15 border-[#5b9cf6]/40 text-[#5b9cf6]'
                    : darkMode
                    ? 'bg-[#1a1a1e] border-[#2a2a30] text-zinc-300 hover:text-white'
                    : 'bg-zinc-100 border-zinc-200 text-zinc-700'
                }`}
              >
                <Search className="w-4 h-4" />
              </button>
            )}

            <button
              type="button"
              onClick={() => setShareModalOpen(true)}
              className={`hidden sm:inline-flex p-2 rounded-xl border transition-colors ${
                darkMode ? 'bg-[#1a1a1e] border-[#2a2a30] text-zinc-300 hover:text-white' : 'bg-zinc-100 border-zinc-200 text-zinc-700'
              }`}
            >
              <Share2 className="w-4 h-4" />
            </button>

            <button
              type="button"
              onClick={() => setRightPanelOpen((prev) => !prev)}
              className={`p-2 rounded-xl border transition-colors ${
                rightPanelOpen
                  ? 'bg-[#5b9cf6]/15 border-[#5b9cf6]/40 text-[#5b9cf6]'
                  : darkMode
                  ? 'bg-[#1a1a1e] border-[#2a2a30] text-zinc-300 hover:text-white'
                  : 'bg-zinc-100 border-zinc-200 text-zinc-700'
              }`}
            >
              <PanelRight className="w-4 h-4" />
            </button>

            <div ref={headerMenuRef} className="relative sm:hidden">
              <button
                type="button"
                onClick={() => setHeaderMenuOpen((prev) => !prev)}
                className={`p-2 rounded-xl border transition-colors ${darkMode ? 'bg-[#1a1a1e] border-[#2a2a30] text-zinc-300' : 'bg-zinc-100 border-zinc-200 text-zinc-700'}`}
              >
                <MoreHorizontal className="w-4 h-4" />
              </button>

              {headerMenuOpen && (
                <div className={`absolute right-0 top-full mt-2 w-48 rounded-2xl border shadow-2xl py-1.5 z-50 text-xs ${darkMode ? 'bg-[#1e1e22] border-[#303036] text-zinc-200' : 'bg-white border-zinc-200 text-zinc-800'}`}>
                  <button
                    type="button"
                    onClick={() => {
                      setHeaderMenuOpen(false);
                      setShareModalOpen(true);
                    }}
                    className={`w-full flex items-center gap-2.5 px-3.5 py-2 text-left ${darkMode ? 'hover:bg-[#2b2b2f]' : 'hover:bg-zinc-100'}`}
                  >
                    <Share2 className="w-3.5 h-3.5 text-sky-400" />
                    <span>Share session</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setHeaderMenuOpen(false);
                      setSettingsTab('voice');
                      setSettingsOpen(true);
                    }}
                    className={`w-full flex items-center gap-2.5 px-3.5 py-2 text-left ${darkMode ? 'hover:bg-[#2b2b2f]' : 'hover:bg-zinc-100'}`}
                  >
                    <WaveformIcon className="w-3.5 h-3.5 text-emerald-400" />
                    <span>Voice & Audio settings</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {inChatSearchOpen && activeNav === 'workspace' && (
          <div className={`px-3 sm:px-4 py-2 border-b flex items-center justify-center ${darkMode ? 'bg-[#161619] border-[#26262c]' : 'bg-zinc-100 border-zinc-200'}`}>
            <div className={`w-full max-w-xl flex items-center gap-2 px-3 py-1.5 rounded-xl border text-xs ${darkMode ? 'bg-[#121214] border-[#5b9cf6]/50 text-white' : 'bg-white border-indigo-400 text-zinc-900'}`}>
              <Search className="w-3.5 h-3.5 text-zinc-400 shrink-0" />
              <input
                ref={searchInputRef}
                type="text"
                value={inChatSearchQuery}
                onChange={(e) => setInChatSearchQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault();
                    if (matchingMessageIds.length > 0) {
                      setActiveMatchIdx((prev) =>
                        e.shiftKey ? (prev - 1 + matchingMessageIds.length) % matchingMessageIds.length : (prev + 1) % matchingMessageIds.length
                      );
                    }
                  } else if (e.key === 'Escape') {
                    setInChatSearchOpen(false);
                    setInChatSearchQuery('');
                  }
                }}
                placeholder="Find in conversation..."
                className="flex-1 bg-transparent outline-none min-w-0"
              />
              {inChatSearchQuery && (
                <span className="text-[11px] font-mono text-zinc-400 shrink-0">
                  {matchingMessageIds.length > 0 ? `${(activeMatchIdx % matchingMessageIds.length) + 1} of ${matchingMessageIds.length}` : '0 of 0'}
                </span>
              )}
              <button
                type="button"
                onClick={() => matchingMessageIds.length > 0 && setActiveMatchIdx((prev) => (prev - 1 + matchingMessageIds.length) % matchingMessageIds.length)}
                className="p-1 rounded hover:bg-zinc-800 text-zinc-400 hover:text-white"
              >
                <ChevronUp className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => matchingMessageIds.length > 0 && setActiveMatchIdx((prev) => (prev + 1) % matchingMessageIds.length)}
                className="p-1 rounded hover:bg-zinc-800 text-zinc-400 hover:text-white"
              >
                <ChevronDown className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => {
                  setInChatSearchOpen(false);
                  setInChatSearchQuery('');
                }}
                className="p-1 rounded hover:bg-zinc-800 text-zinc-400 hover:text-white"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}

        {activeNav === 'context' ? (
          <ContextMemoryView
            darkMode={darkMode}
            memories={memories}
            setMemories={setMemories}
            memoryEnabled={memoryEnabled}
            setMemoryEnabled={setMemoryEnabled}
            indexedFiles={[]}
            selectedModel={selectedModel}
            onStartChatWithContext={(file) => handleNewSession([{ id: `ctx-${Date.now()}`, label: file.value, kind: 'file' }])}
            onBackToWorkspace={() => setActiveNav('workspace')}
          />
        ) : activeNav === 'system' ? (
          <SystemTelemetryView
            darkMode={darkMode}
            metrics={systemMetrics}
            services={systemServices}
            onToggleService={(id) =>
              setSystemServices((prev) => prev.map((s) => (s.id === id ? { ...s, status: s.status === 'online' ? 'offline' : 'online' } : s)))
            }
            onRestartService={(id) => setSystemServices((prev) => prev.map((s) => (s.id === id ? { ...s, status: 'online' } : s)))}
            mcpServers={mcpServers}
            selectedModel={selectedModel}
            whisperModel={whisperModel}
            piperVoice={piperVoice}
            onBackToWorkspace={() => setActiveNav('workspace')}
          />
        ) : isEmptyNewSession ? (
          <div className="flex-1 overflow-y-auto px-3.5 sm:px-6 py-6 flex flex-col items-center justify-center">
            <div className={`w-full ${maxChatWidth} mx-auto space-y-5`}>
              <div className="text-center space-y-1.5">
                <h2 className="text-xl sm:text-2xl font-semibold tracking-tight">{getGreeting()}, Narendra</h2>
                <p className={`text-xs sm:text-sm ${darkMode ? 'text-zinc-400' : 'text-zinc-500'}`}>Speak directly to Jarvis or type an optional prompt below</p>
              </div>

              <JarvisVoiceOrb
                voiceStage={voiceStage}
                liveTranscript={liveTranscript}
                onStartVoice={handleStartVoiceCapture}
                onStopVoice={handleStopAndSendVoice}
                onInterruptTts={() => setVoiceStage('idle')}
                whisperModel={whisperModel}
                piperVoice={piperVoice}
                wakeWordEnabled={wakeWordEnabled}
                setWakeWordEnabled={setWakeWordEnabled}
                autoSpeak={autoSpeak}
                setAutoSpeak={setAutoSpeak}
                darkMode={darkMode}
              />

              <Composer
                aria-label="Message"
                mentions={COMPOSER_MENTIONS}
                commands={COMPOSER_COMMANDS}
                initialAttachments={activeSession?.prefillAttachments || []}
                model={selectedModel}
                setModel={setSelectedModel}
                effort={selectedEffort}
                setEffort={setSelectedEffort}
                webSearch={webSearchEnabled}
                setWebSearch={setWebSearchEnabled}
                memoryEnabled={memoryEnabled}
                setMemoryEnabled={setMemoryEnabled}
                approvalMode={approvalMode}
                setApprovalMode={setApprovalMode}
                onSubmit={({ text, attachments }) => runAgentTurn({ text, attachments, viaVoice: false })}
                onStop={handleComposerStop}
                darkMode={darkMode}
                sendWithEnter={sendWithEnter}
                availableModels={availableModels}
                agents={piAgents}
                selectedAgentId={activeSession?.agentId || ''}
                onSelectAgent={handleSelectAgent}
                prompt={prompt}
                setPrompt={setPrompt}
              >
                <ComposerAttachments />
                <ComposerInput aria-label="Prompt" placeholder="Optional: Type a command, @mention a file, or /slash...">
                  <ComposerTriggerMenu />
                </ComposerInput>
                <div className="px-2 sm:px-2.5 pb-2.5 flex flex-wrap sm:flex-nowrap items-center justify-between gap-1.5">
                    <div className="flex flex-wrap items-center gap-1 sm:gap-1.5 min-w-0 flex-1">
                      <ComposerAttach />
                      <ComposerAgentSelector />
                      <ComposerModelSelector />
                      <ComposerApprovalSelector />
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0 ml-auto">
                    <ComposerMic />
                    <ComposerSubmit />
                    <ComposerStop />
                  </div>
                </div>
              </Composer>
            </div>
          </div>
        ) : (
          <>
            <div
              ref={scrollContainerRef}
              onScroll={handleMessagesScroll}
              style={{ scrollbarGutter: 'stable' }}
              className="flex-1 overflow-y-auto px-3 sm:px-6 py-4 sm:py-6"
            >
              <div className={`w-full ${maxChatWidth} mx-auto space-y-5`}>
                {(activeSession?.messages || []).map((msg) => {
                  const isUser = msg.role === 'user';
                  const isMatch = matchingMessageIds.includes(msg.id);
                  const isFocused = focusedMatchMessageId === msg.id;

                  if (isUser) {
                    return (
                      <div key={msg.id} id={`msg-${msg.id}`} className={`flex flex-col items-end ${isFocused ? 'ring-2 ring-amber-400/60 rounded-2xl p-1' : ''}`}>
                        <div className={`max-w-[90%] sm:max-w-[82%] px-3.5 py-2.5 rounded-2xl text-[13px] sm:text-[14px] leading-relaxed whitespace-pre-wrap break-words ${darkMode ? 'bg-[#232328] text-white border border-[#303037]' : 'bg-zinc-900 text-white'}`}>
                          {msg.contextPills && msg.contextPills.length > 0 && (
                            <div className="flex flex-wrap gap-1 mb-1.5">
                              {msg.contextPills.map((pill, idx) => (
                                <span key={idx} className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-black/30 text-zinc-300">
                                  {pill}
                                </span>
                              ))}
                            </div>
                          )}
                          {msg.attachments && msg.attachments.length > 0 && (
                            <div className="flex flex-wrap gap-2 mb-2">
                              {msg.attachments.map((att) =>
                                att.kind === 'image' ? (
                                  <img
                                    key={att.id}
                                    src={`${API_BASE_URL}/api/attachments/${encodeURIComponent(activeSession.id)}/${encodeURIComponent(att.id)}`}
                                    alt={att.name}
                                    className="w-20 h-20 object-cover rounded-lg border border-white/10"
                                  />
                                ) : (
                                  <span key={att.id} className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] bg-black/30 text-zinc-200 max-w-[200px]">
                                    <span className="truncate">{att.name}</span>
                                  </span>
                                )
                              )}
                            </div>
                          )}
                          <div>{highlightSearchText(msg.content, inChatSearchQuery, isFocused)}</div>
                        </div>
                        <div className="flex items-center gap-1.5 text-[11px] text-zinc-500 mt-1 px-1">
                          <span>{msg.viaVoice ? 'You (Voice)' : 'You'}</span>
                          <span>•</span>
                          <span>{msg.timestamp}</span>
                          {msg.content && (
                            <>
                              <button
                                type="button"
                                onClick={() => handleEditUserMessage(msg.content)}
                                className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md transition-colors ${
                                  darkMode ? 'text-zinc-500 hover:text-zinc-200 hover:bg-[#222227]' : 'text-zinc-400 hover:text-zinc-800 hover:bg-zinc-100'
                                }`}
                                title="Edit message"
                              >
                                <Edit3 className="w-3 h-3" />
                              </button>
                              <button
                                type="button"
                                onClick={() => handleCopyResponse(msg.id, msg.content)}
                                className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md transition-colors ${
                                  darkMode ? 'text-zinc-500 hover:text-zinc-200 hover:bg-[#222227]' : 'text-zinc-400 hover:text-zinc-800 hover:bg-zinc-100'
                                }`}
                                title="Copy message"
                              >
                              {copiedMessageId === msg.id ? (
                                <>
                                  <Check className="w-3 h-3 text-emerald-400" />
                                  <span className="text-emerald-400">Copied</span>
                                </>
                              ) : (
                                <Copy className="w-3 h-3" />
                              )}
                            </button>
                            </>
                          )}
                        </div>
                      </div>
                    );
                  }

                  const ModelIcon = selectedModel?.icon || Sparkles;
                  return (
                    <div
                      key={msg.id}
                      id={`msg-${msg.id}`}
                      className={`flex items-start gap-2.5 sm:gap-3 ${
                        isFocused ? 'ring-2 ring-amber-400/70 rounded-2xl p-2 -mx-2' : isMatch ? 'ring-1 ring-amber-400/30 rounded-2xl p-2 -mx-2' : ''
                      }`}
                    >
                      <div className={`hidden sm:flex w-7 h-7 rounded-lg items-center justify-center shrink-0 mt-0.5 border ${darkMode ? 'bg-[#1c1c20] border-[#2c2c32] text-zinc-200' : 'bg-white border-zinc-200 text-zinc-800'}`}>
                        <ModelIcon className="w-3.5 h-3.5" />
                      </div>

                      <div className="flex-1 min-w-0">
                        <div className={`p-3.5 sm:p-4 rounded-2xl border ${darkMode ? 'bg-[#171719] border-[#26262a]' : 'bg-white border-zinc-200 shadow-xs'}`}>

                          {msg.pendingApproval && (
                            <div className="my-2.5 p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 space-y-2.5">
                              <div className="flex items-center gap-2 text-xs font-semibold text-amber-300">
                                <ShieldAlert className="w-4 h-4 shrink-0" />
                                <span>Approval Required: {msg.pendingApproval.tool}</span>
                              </div>
                              <code className="block px-2.5 py-1.5 rounded-lg bg-[#121214] text-xs font-mono text-zinc-200 overflow-x-auto">{msg.pendingApproval.command}</code>
                              <div className="flex items-center gap-2">
                                <button type="button" onClick={() => handleApprovePendingTool(msg.id)} className="px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-zinc-950 text-xs font-semibold">
                                  Approve & Run
                                </button>
                                <button type="button" onClick={() => handleRejectPendingTool(msg.id)} className="px-3 py-1.5 rounded-lg bg-[#242429] hover:bg-[#2f2f36] text-zinc-300 text-xs font-medium">
                                  Decline
                                </button>
                              </div>
                            </div>
                          )}

                          <ChainOfThoughtGroup msg={msg} darkMode={darkMode} />

                          <FormattedMessage content={msg.content} streaming={msg.isStreaming} darkMode={darkMode} searchQuery={inChatSearchQuery} isFocusedMatch={isFocused} />

                          {msg.isStreaming && msg.content && <span className="inline-block w-1.5 h-4 bg-[#5b9cf6] ml-1 animate-pulse align-middle" />}

                          {showCostPerMessage && msg.costBreakdown && !msg.isStreaming && (
                            <div className="mt-3 pt-2.5 border-t border-[#242429] flex items-center justify-between text-[11px] font-mono text-zinc-500">
                              <span>
                                {msg.costBreakdown.inputTokens} in · {msg.costBreakdown.outputTokens} out tokens
                              </span>
                              <span>{msg.costBreakdown.totalCost}</span>
                            </div>
                          )}
                        </div>
                        <div className="flex items-center gap-1.5 text-[11px] text-zinc-500 mt-1.5">
                          <span className="sm:hidden inline-flex items-center justify-center w-4 h-4 rounded bg-[#222227] text-zinc-200">
                            <ModelIcon className="w-2.5 h-2.5" />
                          </span>
                          <span className="font-medium text-zinc-400">Jarvis · {selectedModel.name}</span>
                          <span>•</span>
                          <span>{msg.timestamp}</span>
                          {!msg.isStreaming && msg.content && (
                            <button
                              type="button"
                              onClick={() => handleCopyResponse(msg.id, msg.content)}
                              className={`ml-auto inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md transition-colors ${
                                darkMode ? 'text-zinc-500 hover:text-zinc-200 hover:bg-[#222227]' : 'text-zinc-400 hover:text-zinc-800 hover:bg-zinc-100'
                              }`}
                              title="Copy response"
                            >
                              {copiedMessageId === msg.id ? (
                                <>
                                  <Check className="w-3 h-3 text-emerald-400" />
                                  <span className="text-emerald-400">Copied</span>
                                </>
                              ) : (
                                <Copy className="w-3 h-3" />
                              )}
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
                <div ref={messagesEndRef} />
              </div>
            </div>

            <div className="relative px-3 sm:px-6 pb-3 sm:pb-4 pt-1 shrink-0">
              {showScrollToBottom && (
                <div className="pointer-events-none absolute -top-11 left-0 right-0 flex justify-center z-20">
                  <button
                    type="button"
                    onClick={() => scrollToBottom('smooth')}
                    aria-label="Scroll to bottom"
                    title="Scroll to bottom"
                    className={`pointer-events-auto inline-flex items-center justify-center w-8 h-8 rounded-full border shadow-md transition-all ${
                      darkMode
                        ? 'bg-[#1f1f24]/95 border-[#32323a] text-zinc-200 hover:bg-[#2a2a32] hover:text-white'
                        : 'bg-white/95 border-zinc-200 text-zinc-700 hover:bg-zinc-50 hover:text-zinc-900'
                    }`}
                  >
                    <ArrowDown className="w-4 h-4" />
                  </button>
                </div>
              )}
              <div className={`w-full ${maxChatWidth} mx-auto`}>
                <ActiveVoicePipelineBar
                  voiceStage={voiceStage}
                  liveTranscript={liveTranscript}
                  onStartVoice={handleStartVoiceCapture}
                  onStopVoice={handleStopAndSendVoice}
                  onInterruptTts={() => setVoiceStage('idle')}
                  autoSpeak={autoSpeak}
                  setAutoSpeak={setAutoSpeak}
                  wakeWordEnabled={wakeWordEnabled}
                  setWakeWordEnabled={setWakeWordEnabled}
                  darkMode={darkMode}
                />

                <Composer
                  aria-label="Message"
                  mentions={COMPOSER_MENTIONS}
                  commands={COMPOSER_COMMANDS}
                  initialAttachments={[]}
                  model={selectedModel}
                  setModel={setSelectedModel}
                  effort={selectedEffort}
                  setEffort={setSelectedEffort}
                  webSearch={webSearchEnabled}
                  setWebSearch={setWebSearchEnabled}
                  memoryEnabled={memoryEnabled}
                  setMemoryEnabled={setMemoryEnabled}
                  approvalMode={approvalMode}
                  setApprovalMode={setApprovalMode}
                  onSubmit={({ text, attachments }) => runAgentTurn({ text, attachments, viaVoice: false })}
                  onStop={handleComposerStop}
                  darkMode={darkMode}
                  sendWithEnter={sendWithEnter}
                  availableModels={availableModels}
                  agents={piAgents}
                  selectedAgentId={activeSession?.agentId || ''}
                  onSelectAgent={handleSelectAgent}
                  prompt={prompt}
                  setPrompt={setPrompt}
                >
                  <ComposerAttachments />
                  <ComposerInput aria-label="Prompt" placeholder="Optional: Type a command, @mention a file, or /slash...">
                    <ComposerTriggerMenu />
                  </ComposerInput>
                  <div className="px-2 sm:px-2.5 pb-2.5 flex flex-wrap sm:flex-nowrap items-center justify-between gap-1.5">
                    <div className="flex flex-wrap items-center gap-1 sm:gap-1.5 min-w-0 flex-1">
                      <ComposerAttach />
                      <ComposerAgentSelector />
                      <ComposerModelSelector />
                      <ComposerApprovalSelector />
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0 ml-auto">
                      <ComposerMic />
                      <ComposerSubmit />
                      <ComposerStop />
                    </div>
                  </div>
                </Composer>
              </div>
            </div>
          </>
        )}
      </main>

      <PreviewPanel
        isOpen={rightPanelOpen}
        onClose={() => setRightPanelOpen(false)}
        rightPanelTab={rightPanelTab}
        setRightPanelTab={setRightPanelTab}
        browserDisplayMode={browserDisplayMode}
        setBrowserDisplayMode={setBrowserDisplayMode}
        rightPanelWidth={rightPanelWidth}
        onStartResize={() => {
          isResizingRef.current = true;
        }}
        browserUrl={browserUrl}
        setBrowserUrl={setBrowserUrl}
        browserInput={browserInput}
        setBrowserInput={setBrowserInput}
        playwrightStreamFrame={playwrightStreamFrame}
        terminalLogs={terminalLogs}
        terminalCmd={terminalCmd}
        setTerminalCmd={setTerminalCmd}
        onTerminalSubmit={handleTerminalSubmit}
        darkMode={darkMode}
      />

      {shareModalOpen && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl bg-[#171719] border border-[#2a2a30] p-5 space-y-4 text-zinc-200 shadow-2xl">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">Export Local Session Snapshot</h3>
              <button type="button" onClick={() => setShareModalOpen(false)} className="p-1 rounded-lg text-zinc-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-xs text-zinc-400 leading-relaxed">
              Copy a local Markdown transcript of <strong className="text-white">{activeSession?.title}</strong> including tool outputs.
            </p>
            <div className="flex items-center gap-2">
              <input readOnly value={`jarvis://session/${activeSession?.id}`} className="flex-1 px-3 py-2 rounded-xl bg-[#121214] border border-[#28282e] text-xs font-mono text-zinc-300 outline-none" />
              <button
                type="button"
                onClick={() => {
                  const md = (activeSession?.messages || []).map((m) => `### ${m.role.toUpperCase()}\n${m.content}`).join('\n\n');
                  navigator?.clipboard?.writeText(md);
                  setCopiedShare(true);
                  setTimeout(() => setCopiedShare(false), 1800);
                }}
                className="px-3.5 py-2 rounded-xl bg-[#5b9cf6] text-[#121214] text-xs font-semibold shrink-0"
              >
                {copiedShare ? 'Copied!' : 'Copy Markdown'}
              </button>
            </div>
          </div>
        </div>
      )}

      <SettingsModal
        isOpen={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        initialTab={settingsTab}
        themeMode={themeMode}
        setThemeMode={(v) => persistSetting('general', 'theme', v, setThemeMode, themeMode)}
        responseWidth={responseWidth}
        setResponseWidth={(v) => persistSetting('general', 'response_width', v, setResponseWidth, responseWidth)}
        sendWithEnter={sendWithEnter}
        setSendWithEnter={(v) => persistSetting('general', 'send_with_enter', v, setSendWithEnter, sendWithEnter)}
        showThinking={showThinking}
        setShowThinking={(v) => persistSetting('general', 'show_thinking', v, setShowThinking, showThinking)}
        showCostPerMessage={showCostPerMessage}
        setShowCostPerMessage={(v) => persistSetting('general', 'show_cost_per_message', v, setShowCostPerMessage, showCostPerMessage)}
        whisperModel={whisperModel}
        setWhisperModel={(v) => persistSetting('voice_audio', 'stt_model', v, setWhisperModel, whisperModel)}
        piperVoice={piperVoice}
        setPiperVoice={(v) => persistSetting('voice_audio', 'tts_voice', v, setPiperVoice, piperVoice)}
        wakeWordEnabled={wakeWordEnabled}
        setWakeWordEnabled={(v) => persistSetting('voice_audio', 'voice_activation', v, setWakeWordEnabled, wakeWordEnabled)}
        autoSpeak={autoSpeak}
        setAutoSpeak={(v) => persistSetting('voice_audio', 'auto_speak', v, setAutoSpeak, autoSpeak)}
        mcpServers={mcpServers}
        setMcpServers={setMcpServers}
        enabledModelIds={enabledModelIds}
        setEnabledModelIds={setEnabledModelIds}
        defaultEffort={selectedEffort}
        setDefaultEffort={setSelectedEffort}
        providers={providers}
        setProviders={setProviders}
        agents={agents}
        activeAgentId={activeAgentId}
        setActiveAgentId={setActiveAgentId}
        skills={skills}
        setSkills={setSkills}
        subAgents={subAgents}
        setSubAgents={setSubAgents}
        approvalMode={approvalMode}
        setApprovalMode={setApprovalMode}
        toolPermissions={toolPermissions}
        setToolPermissions={setToolPermissions}
        memories={memories}
        setMemories={setMemories}
        connectors={connectors}
        setConnectors={setConnectors}
      />
    </div>
  );
}
