import React, { useState, useEffect } from 'react';
import {
  BookOpen,
  Bot,
  Cloud,
  Cpu,
  Eye,
  EyeOff,
  Folder,
  GitBranch,
  Monitor,
  Moon,
  Plug,
  Server,
  Settings,
  Shield,
  Sun,
  User,
  X,
  Zap
} from 'lucide-react';
import { APPROVAL_OPTIONS, EFFORT_OPTIONS, MODEL_OPTIONS } from '../../constants/index.js';
import { WaveformIcon } from '../../icons/CustomIcons.jsx';
import { SettingsToggle } from '../shared/SettingsToggle.jsx';

export function SettingsModal({
  isOpen,
  onClose,
  initialTab = 'general',
  themeMode,
  setThemeMode,
  responseWidth,
  setResponseWidth,
  sendWithEnter,
  setSendWithEnter,
  showThinking,
  setShowThinking,
  showCostPerMessage,
  setShowCostPerMessage,
  whisperModel,
  setWhisperModel,
  piperVoice,
  setPiperVoice,
  wakeWordEnabled,
  setWakeWordEnabled,
  autoSpeak,
  setAutoSpeak,
  mcpServers,
  setMcpServers,
  enabledModelIds,
  setEnabledModelIds,
  defaultEffort,
  setDefaultEffort,
  providers,
  setProviders,
  agents,
  activeAgentId,
  setActiveAgentId,
  skills,
  setSkills,
  subAgents,
  setSubAgents,
  approvalMode,
  setApprovalMode,
  toolPermissions,
  setToolPermissions,
  memories,
  setMemories,
  connectors,
  setConnectors
}) {
  const [activeTab, setActiveTab] = useState(initialTab);
  const [newMcpName, setNewMcpName] = useState('');
  const [newMcpCmd, setNewMcpCmd] = useState('');
  const [revealedKeys, setRevealedKeys] = useState({});

  useEffect(() => {
    if (isOpen && initialTab) setActiveTab(initialTab);
  }, [isOpen, initialTab]);

  if (!isOpen) return null;

  const activeConnectorsCount = connectors.filter((c) => c.connected).length;

  const primaryNav = [
    { id: 'general', label: 'General', icon: Settings },
    { id: 'voice', label: 'Voice & Audio', icon: WaveformIcon },
    { id: 'personalization', label: 'Personalization', icon: User },
    { id: 'memory', label: 'Memory', icon: BookOpen, badge: memories.length },
    { id: 'connectors', label: 'Connectors', icon: Plug, badge: activeConnectorsCount },
    { id: 'project-knowledge', label: 'Project knowledge', icon: Folder }
  ];

  const runtimeNav = [
    { id: 'mcp', label: 'MCP', icon: Server, badge: mcpServers.length },
    { id: 'models', label: 'Models', icon: Cpu },
    { id: 'providers', label: 'Providers', icon: Cloud },
    { id: 'agents', label: 'Agents', icon: Bot },
    { id: 'skills', label: 'Skills', icon: Zap },
    { id: 'subagents', label: 'SubAgents', icon: GitBranch },
    { id: 'permissions', label: 'Permissions', icon: Shield }
  ];

  const renderTabContent = () => {
    switch (activeTab) {
      case 'general':
        return (
          <div className="space-y-8">
            <div>
              <h3 className="text-xs font-semibold text-zinc-400 pb-3 border-b border-[#26262a]">Appearance</h3>
              <div className="py-4 border-b border-[#26262a] flex items-center justify-between gap-4">
                <div>
                  <div className="text-sm font-medium text-white">Theme</div>
                  <div className="text-xs text-zinc-400 mt-0.5">System follows your device.</div>
                </div>
                <div className="inline-flex items-center p-1 rounded-xl bg-[#18181b] border border-[#2a2a2f]">
                  {[
                    { id: 'light', icon: Sun },
                    { id: 'dark', icon: Moon },
                    { id: 'system', icon: Monitor }
                  ].map((opt) => {
                    const Icon = opt.icon;
                    const active = themeMode === opt.id;
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => setThemeMode(opt.id)}
                        className={`p-2 rounded-lg transition-colors ${
                          active ? 'bg-[#28282d] text-white border border-[#38383f]' : 'text-zinc-500 hover:text-zinc-300'
                        }`}
                      >
                        <Icon className="w-4 h-4" />
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="py-4 border-b border-[#26262a] flex items-center justify-between gap-4">
                <div className="text-sm font-medium text-white">Response width</div>
                <div className="inline-flex items-center p-1 rounded-xl bg-[#18181b] border border-[#2a2a2f] text-xs font-medium">
                  {['standard', 'wide'].map((w) => (
                    <button
                      key={w}
                      type="button"
                      onClick={() => setResponseWidth(w)}
                      className={`px-3.5 py-1.5 rounded-lg capitalize transition-colors ${
                        responseWidth === w ? 'bg-[#28282d] text-white border border-[#38383f]' : 'text-zinc-400 hover:text-zinc-200'
                      }`}
                    >
                      {w}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div>
              <h3 className="text-xs font-semibold text-zinc-400 pb-3 border-b border-[#26262a]">Chat</h3>
              <div className="py-4 border-b border-[#26262a] flex items-center justify-between gap-4">
                <div>
                  <div className="text-sm font-medium text-white">Send with Enter</div>
                  <div className="text-xs text-zinc-400 mt-0.5">Shift+Enter adds a new line. Off, use Cmd+Enter to send.</div>
                </div>
                <SettingsToggle checked={sendWithEnter} onChange={setSendWithEnter} />
              </div>

              <div className="py-4 border-b border-[#26262a] flex items-center justify-between gap-4">
                <div>
                  <div className="text-sm font-medium text-white">Show thinking</div>
                  <div className="text-xs text-zinc-400 mt-0.5">Open the reasoning summary on each answer.</div>
                </div>
                <SettingsToggle checked={showThinking} onChange={setShowThinking} />
              </div>

              <div className="py-4 flex items-center justify-between gap-4">
                <div>
                  <div className="text-sm font-medium text-white">Show cost per message</div>
                  <div className="text-xs text-zinc-400 mt-0.5">Under each reply, with a breakdown.</div>
                </div>
                <SettingsToggle checked={showCostPerMessage} onChange={setShowCostPerMessage} />
              </div>
            </div>
          </div>
        );

      case 'voice':
        return (
          <div className="p-4 rounded-2xl bg-[#18181c] border border-[#28282e] space-y-4">
            <div className="flex items-center justify-between gap-4">
              <div>
                <div className="text-sm font-medium text-white">Whisper STT Checkpoint</div>
                <div className="text-xs text-zinc-400 mt-0.5">Local speech-to-text acoustic model on CUDA</div>
              </div>
              <select
                value={whisperModel}
                onChange={(e) => setWhisperModel(e.target.value)}
                className="px-3 py-1.5 rounded-xl bg-[#121214] border border-[#2c2c32] text-xs text-white outline-none"
              >
                <option value="whisper-large-v3-turbo">whisper-large-v3-turbo</option>
                <option value="whisper-distil-large-v3">whisper-distil-large-v3</option>
                <option value="whisper-medium.en">whisper-medium.en</option>
              </select>
            </div>

            <div className="flex items-center justify-between gap-4 pt-3 border-t border-[#26262c]">
              <div>
                <div className="text-sm font-medium text-white">Piper TTS Voice</div>
                <div className="text-xs text-zinc-400 mt-0.5">Local neural ONNX voice synthesis</div>
              </div>
              <select
                value={piperVoice}
                onChange={(e) => setPiperVoice(e.target.value)}
                className="px-3 py-1.5 rounded-xl bg-[#121214] border border-[#2c2c32] text-xs text-white outline-none"
              >
                <option value="piper-en_GB-alan-medium">en_GB-alan-medium (Jarvis)</option>
                <option value="piper-en_US-ryan-high">en_US-ryan-high</option>
                <option value="piper-en_US-lessac-medium">en_US-lessac-medium</option>
              </select>
            </div>

            <div className="flex items-center justify-between gap-4 pt-3 border-t border-[#26262c]">
              <div>
                <div className="text-sm font-medium text-white">Wake Word Detection</div>
                <div className="text-xs text-zinc-400 mt-0.5">Listen for “Hey Jarvis” via local openWakeWord</div>
              </div>
              <SettingsToggle checked={wakeWordEnabled} onChange={setWakeWordEnabled} />
            </div>

            <div className="flex items-center justify-between gap-4 pt-3 border-t border-[#26262c]">
              <div>
                <div className="text-sm font-medium text-white">Auto-Speak Responses</div>
                <div className="text-xs text-zinc-400 mt-0.5">Stream assistant answers through Piper TTS automatically</div>
              </div>
              <SettingsToggle checked={autoSpeak} onChange={setAutoSpeak} />
            </div>
          </div>
        );

      case 'mcp':
        return (
          <div className="space-y-4">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!newMcpName.trim() || !newMcpCmd.trim()) return;
                setMcpServers((prev) => [...prev, { id: `mcp-${Date.now()}`, name: newMcpName.trim(), command: newMcpCmd.trim(), tools: 4, enabled: true }]);
                setNewMcpName('');
                setNewMcpCmd('');
              }}
              className="flex flex-col sm:flex-row gap-2"
            >
              <input value={newMcpName} onChange={(e) => setNewMcpName(e.target.value)} placeholder="Server name" className="px-3 py-2 rounded-xl bg-[#18181c] border border-[#2a2a30] text-xs text-white outline-none" />
              <input value={newMcpCmd} onChange={(e) => setNewMcpCmd(e.target.value)} placeholder="Command" className="flex-1 px-3 py-2 rounded-xl bg-[#18181c] border border-[#2a2a30] text-xs font-mono text-white outline-none" />
              <button type="submit" className="px-4 py-2 rounded-xl bg-[#5b9cf6] text-[#121214] text-xs font-semibold shrink-0">Add MCP</button>
            </form>
            <div className="space-y-2.5">
              {mcpServers.map((s) => (
                <div key={s.id} className="p-3.5 rounded-xl bg-[#18181c] border border-[#28282e] flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-white">{s.name}</div>
                    <div className="text-xs font-mono text-zinc-400 truncate mt-0.5">{s.command}</div>
                  </div>
                  <SettingsToggle
                    checked={s.enabled}
                    onChange={(val) => setMcpServers((prev) => prev.map((item) => (item.id === s.id ? { ...item, enabled: val } : item)))}
                  />
                </div>
              ))}
            </div>
          </div>
        );

      case 'models':
        return (
          <div className="space-y-5">
            <div className="p-3.5 rounded-xl bg-[#18181c] border border-[#28282e] flex items-center justify-between">
              <div className="text-sm font-medium text-white">Default Reasoning Effort</div>
              <div className="inline-flex p-1 rounded-xl bg-[#121214] border border-[#28282e] text-xs">
                {EFFORT_OPTIONS.map((lvl) => (
                  <button key={lvl} type="button" onClick={() => setDefaultEffort(lvl)} className={`px-3 py-1 rounded-lg ${defaultEffort === lvl ? 'bg-[#2a2a30] text-white' : 'text-zinc-400'}`}>
                    {lvl}
                  </button>
                ))}
              </div>
            </div>
            <div className="space-y-2">
              {MODEL_OPTIONS.map((m) => (
                <div key={m.id} className="p-3.5 rounded-xl bg-[#18181c] border border-[#28282e] flex items-center justify-between">
                  <div>
                    <div className="text-sm font-medium text-white">{m.name}</div>
                    <div className="text-xs text-zinc-400">{m.provider} · {m.context}</div>
                  </div>
                  <SettingsToggle
                    checked={enabledModelIds.includes(m.id)}
                    onChange={(val) => {
                      if (!val && enabledModelIds.length <= 1) return;
                      setEnabledModelIds((prev) => (val ? [...prev, m.id] : prev.filter((id) => id !== m.id)));
                    }}
                  />
                </div>
              ))}
            </div>
          </div>
        );

      case 'providers':
        return (
          <div className="space-y-3">
            {providers.map((p) => (
              <div key={p.id} className="p-4 rounded-xl bg-[#18181c] border border-[#28282e] space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-white">{p.name}</span>
                  <span className="text-[11px] font-mono text-emerald-400">{p.status}</span>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type={revealedKeys[p.id] ? 'text' : 'password'}
                    value={p.apiKey}
                    onChange={(e) => setProviders((prev) => prev.map((item) => (item.id === p.id ? { ...item, apiKey: e.target.value } : item)))}
                    className="flex-1 px-3 py-1.5 rounded-lg bg-[#121214] border border-[#2a2a30] text-xs font-mono text-zinc-200 outline-none"
                  />
                  <button type="button" onClick={() => setRevealedKeys((prev) => ({ ...prev, [p.id]: !prev[p.id] }))} className="p-2 rounded-lg bg-[#24242a] text-zinc-400 hover:text-white">
                    {revealedKeys[p.id] ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>
            ))}
          </div>
        );

      case 'agents':
        return (
          <div className="space-y-2.5">
            {agents.map((ag) => (
              <button
                key={ag.id}
                type="button"
                onClick={() => setActiveAgentId(ag.id)}
                className={`w-full p-4 rounded-xl border text-left transition-colors ${ag.id === activeAgentId ? 'bg-[#222228] border-[#5b9cf6]' : 'bg-[#18181c] border-[#28282e]'}`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-white">{ag.name}</span>
                  {ag.id === activeAgentId && <span className="text-xs font-medium text-[#5b9cf6]">Active</span>}
                </div>
                <p className="text-xs text-zinc-400 mt-1">{ag.description}</p>
              </button>
            ))}
          </div>
        );

      case 'skills':
        return (
          <div className="space-y-2.5">
            {skills.map((sk) => (
              <div key={sk.id} className="p-3.5 rounded-xl bg-[#18181c] border border-[#28282e] flex items-center justify-between gap-3">
                <div>
                  <div className="text-xs font-mono font-semibold text-emerald-400">/{sk.name}</div>
                  <div className="text-xs text-zinc-400 mt-0.5">{sk.description}</div>
                </div>
                <SettingsToggle
                  checked={sk.enabled}
                  onChange={(val) => setSkills((prev) => prev.map((item) => (item.id === sk.id ? { ...item, enabled: val } : item)))}
                />
              </div>
            ))}
          </div>
        );

      case 'subagents':
        return (
          <div className="space-y-2.5">
            {subAgents.map((sub) => (
              <div key={sub.id} className="p-3.5 rounded-xl bg-[#18181c] border border-[#28282e] flex items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-medium text-white">{sub.name}</div>
                  <div className="text-xs text-zinc-400 mt-0.5">{sub.role}</div>
                </div>
                <SettingsToggle
                  checked={sub.enabled}
                  onChange={(val) => setSubAgents((prev) => prev.map((item) => (item.id === sub.id ? { ...item, enabled: val } : item)))}
                />
              </div>
            ))}
          </div>
        );

      case 'permissions':
        return (
          <div className="space-y-5">
            <div className="space-y-2">
              <div className="text-xs font-semibold text-zinc-400">Default Approval Mode</div>
              {APPROVAL_OPTIONS.map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setApprovalMode(opt.id)}
                  className={`w-full p-3.5 rounded-xl border flex items-center justify-between text-left ${approvalMode === opt.id ? 'bg-[#222228] border-[#5b9cf6]' : 'bg-[#18181c] border-[#28282e]'}`}
                >
                  <div>
                    <div className="text-sm font-medium text-white">{opt.label}</div>
                    <div className="text-xs text-zinc-400">{opt.description}</div>
                  </div>
                  {opt.risky && <span className="text-xs font-semibold text-rose-400">Risky</span>}
                </button>
              ))}
            </div>
            <div className="space-y-2">
              <div className="text-xs font-semibold text-zinc-400">Per-Tool Policies</div>
              {Object.entries(toolPermissions).map(([tool, policy]) => (
                <div key={tool} className="p-3 rounded-xl bg-[#18181c] border border-[#28282e] flex items-center justify-between">
                  <span className="text-xs font-mono text-zinc-200">{tool}</span>
                  <select
                    value={policy}
                    onChange={(e) => setToolPermissions((prev) => ({ ...prev, [tool]: e.target.value }))}
                    className="px-2.5 py-1 rounded-lg bg-[#121214] border border-[#2c2c32] text-xs text-white outline-none"
                  >
                    <option value="allow">Allow</option>
                    <option value="ask">Ask</option>
                    <option value="deny">Deny</option>
                  </select>
                </div>
              ))}
            </div>
          </div>
        );

      case 'memory':
        return (
          <div className="space-y-2.5">
            {memories.map((m) => (
              <div key={m.id} className="p-3 rounded-xl bg-[#18181c] border border-[#28282e] flex items-center justify-between gap-3">
                <span className="text-xs text-zinc-200">{m.text}</span>
                <button type="button" onClick={() => setMemories((prev) => prev.filter((item) => item.id !== m.id))} className="text-xs text-rose-400 hover:underline shrink-0">
                  Remove
                </button>
              </div>
            ))}
          </div>
        );

      case 'connectors':
        return (
          <div className="space-y-2.5">
            {connectors.map((c) => (
              <div key={c.id} className="p-3.5 rounded-xl bg-[#18181c] border border-[#28282e] flex items-center justify-between">
                <div>
                  <div className="text-sm font-medium text-white">{c.name}</div>
                  <div className="text-xs text-zinc-400">{c.description}</div>
                </div>
                <SettingsToggle
                  checked={c.connected}
                  onChange={(val) => setConnectors((prev) => prev.map((item) => (item.id === c.id ? { ...item, connected: val } : item)))}
                />
              </div>
            ))}
          </div>
        );

      default:
        return (
          <div className="p-4 rounded-xl bg-[#18181c] border border-[#28282e] text-xs text-zinc-400">
            Local workspace indexed at <code className="text-zinc-200">~/projects/omni-agent</code>.
          </div>
        );
    }
  };

  const allTabs = [...primaryNav, ...runtimeNav];
  const currentTabObj = allTabs.find((t) => t.id === activeTab) || allTabs[0];

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-xs flex items-center justify-center p-2 sm:p-4">
      <div className="w-full max-w-4xl h-[88dvh] sm:h-[620px] rounded-2xl bg-[#141416] border border-[#28282e] text-zinc-200 shadow-2xl flex flex-col md:flex-row overflow-hidden">
        <div className="md:w-60 bg-[#111113] border-b md:border-b-0 md:border-r border-[#242429] flex flex-col shrink-0">
          <div className="px-4 py-3.5 flex items-center justify-between">
            <span className="text-sm font-semibold text-white">Settings</span>
            <button type="button" onClick={onClose} className="md:hidden p-1.5 rounded-lg text-zinc-400 hover:text-white">
              <X className="w-4 h-4" />
            </button>
          </div>

          <div className="flex md:flex-col overflow-x-auto md:overflow-y-auto px-2.5 pb-2.5 md:pb-4 gap-1 no-scrollbar flex-1">
            {primaryNav.map((tab) => {
              const Icon = tab.icon;
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex items-center justify-between gap-2 px-3 py-2 rounded-xl text-xs font-medium whitespace-nowrap transition-colors ${
                    active ? 'bg-[#232328] text-white' : 'text-zinc-400 hover:text-zinc-200 hover:bg-[#1a1a1e]'
                  }`}
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className="w-3.5 h-3.5 shrink-0" />
                    <span>{tab.label}</span>
                  </span>
                  {tab.badge !== undefined && <span className="text-[11px] text-zinc-500">{tab.badge}</span>}
                </button>
              );
            })}

            <div className="hidden md:block my-2 border-t border-[#242429]" />

            {runtimeNav.map((tab) => {
              const Icon = tab.icon;
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex items-center justify-between gap-2 px-3 py-2 rounded-xl text-xs font-medium whitespace-nowrap transition-colors ${
                    active ? 'bg-[#232328] text-white' : 'text-zinc-400 hover:text-zinc-200 hover:bg-[#1a1a1e]'
                  }`}
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className="w-3.5 h-3.5 shrink-0" />
                    <span>{tab.label}</span>
                  </span>
                  {tab.badge !== undefined && <span className="text-[11px] text-zinc-500">{tab.badge}</span>}
                </button>
              );
            })}
          </div>

          <div className="hidden md:flex items-center gap-2.5 p-3.5 border-t border-[#242429]">
            <div className="w-8 h-8 rounded-full bg-[#242429] text-xs font-semibold text-white flex items-center justify-center">NR</div>
            <div className="min-w-0">
              <div className="text-xs font-medium text-white truncate">Narendra</div>
              <div className="text-[11px] text-zinc-500">Local Desktop</div>
            </div>
          </div>
        </div>

        <div className="flex-1 flex flex-col min-w-0">
          <div className="px-5 sm:px-7 pt-5 pb-3 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-white">{currentTabObj.label}</h2>
            <button type="button" onClick={onClose} className="hidden md:flex p-1.5 rounded-lg text-zinc-400 hover:text-white hover:bg-[#222227]">
              <X className="w-4 h-4" />
            </button>
          </div>
          <div className="flex-1 overflow-y-auto px-5 sm:px-7 pb-6">{renderTabContent()}</div>
        </div>
      </div>
    </div>
  );
}
