import React, { useState, useEffect } from 'react';
import { API_BASE_URL } from '../../config/runtime.js';
import { Copy, Plus } from 'lucide-react';
import { SettingsToggle } from '../shared/SettingsToggle.jsx';

const BUILTIN_SUBAGENTS = [
  {
    id: 'explore',
    displayName: 'Explore',
    builtIn: true,
    enabled: true,
    description: 'Quickly inspect a codebase without modifying it',
    systemInstructions:
      'Explore the codebase to answer the delegated question. Do not modify files. Report concrete findings with file paths and relevant symbols.',
    tools: { read: true, bash: false, edit: false, write: false, grep: true, find: true, ls: true },
    resources: { loadSkills: false, loadExtensions: false, connectMcp: false }
  },
  {
    id: 'general-purpose',
    displayName: 'General purpose',
    builtIn: true,
    enabled: true,
    description: 'Full-capability sub-agent for multi-step coding and research tasks',
    systemInstructions:
      'Complete the delegated task autonomously using available tools. Verify your changes before reporting back.',
    tools: { read: true, bash: true, edit: true, write: true, grep: true, find: true, ls: true },
    resources: { loadSkills: true, loadExtensions: false, connectMcp: true }
  },
  {
    id: 'plan',
    displayName: 'Plan',
    builtIn: true,
    enabled: true,
    description: 'Analyze requirements and design an implementation plan',
    systemInstructions:
      'Inspect the codebase and produce a concise, actionable implementation plan without modifying files.',
    tools: { read: true, bash: false, edit: false, write: false, grep: true, find: true, ls: true },
    resources: { loadSkills: false, loadExtensions: false, connectMcp: false }
  }
];

const ALL_TOOLS = ['read', 'bash', 'edit', 'write', 'grep', 'find', 'ls'];

export function PiSubagentsView({ darkMode = true }) {
  const [builtinEnabled, setBuiltinEnabled] = useState(false);
  const [concurrency, setConcurrency] = useState(10);
  const [profiles, setProfiles] = useState(BUILTIN_SUBAGENTS);
  const [selectedId, setSelectedId] = useState('explore');
  const [note, setNote] = useState('');

  useEffect(() => {
    fetch(`${API_BASE_URL}/settings/pi/subagents`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data?.note) setNote(data.note);
      })
      .catch(() => {});
  }, []);

  const selected = profiles.find((p) => p.id === selectedId) || profiles[0];

  const handleDuplicate = () => {
    if (!selected) return;
    const newId = `${selected.id}-copy-${Date.now().toString().slice(-4)}`;
    const copy = {
      ...selected,
      id: newId,
      displayName: `${selected.displayName} (Copy)`,
      builtIn: false
    };
    setProfiles((prev) => [...prev, copy]);
    setSelectedId(newId);
  };

  const handleNewSubagent = () => {
    const newId = `custom-${Date.now().toString().slice(-4)}`;
    const created = {
      id: newId,
      displayName: 'New Sub-agent',
      builtIn: false,
      enabled: true,
      description: '',
      systemInstructions: '',
      tools: { read: true, bash: false, edit: false, write: false, grep: true, find: true, ls: true },
      resources: { loadSkills: false, loadExtensions: false, connectMcp: false }
    };
    setProfiles((prev) => [...prev, created]);
    setSelectedId(newId);
  };

  const updateSelected = (patch) => {
    setProfiles((prev) => prev.map((p) => (p.id === selected.id ? { ...p, ...patch } : p)));
  };

  const mutedText = darkMode ? 'text-[#8e8e93]' : 'text-zinc-500';
  const sidebarSurface = darkMode ? 'bg-[#121214] border-[#242428]' : 'bg-zinc-50 border-zinc-200';
  const cardSurface = darkMode ? 'bg-[#171719] border-[#26262a]' : 'bg-white border-zinc-200';

  return (
    <div className="flex flex-col gap-3">
      {/* Top Toggle Header */}
      <div className="flex items-center justify-between gap-4 pb-1">
        <div>
          <div className="text-sm font-semibold text-white">Enable Pi Web built-in sub-agents</div>
          <div className={`text-xs ${mutedText}`}>
            Provides Pi Web&apos;s integrated Agent tools and disables a conflicting pi-subagents extension.
          </div>
        </div>
        <div className="flex items-center gap-3 shrink-0">
          <span className={`text-xs ${mutedText}`}>Concurrent sub-agents</span>
          <input
            type="number"
            min={1}
            max={32}
            value={concurrency}
            onChange={(e) => setConcurrency(Number(e.target.value) || 1)}
            className="w-14 px-2 py-1 rounded-lg border border-[#2c2c32] bg-[#121214] text-xs text-white text-center outline-none"
          />
          <SettingsToggle checked={builtinEnabled} onChange={setBuiltinEnabled} />
        </div>
      </div>

      {/* Split Pane */}
      <div className="flex h-[calc(85dvh-220px)] min-h-[340px] border rounded-xl overflow-hidden border-[#26262a]">
        {/* Left Sidebar */}
        <div className={`w-64 shrink-0 border-r flex flex-col ${sidebarSurface}`}>
          <div className="flex-1 overflow-y-auto p-3 space-y-3">
            <div className="space-y-1">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400 px-1">
                BUILT-IN
              </div>
              {profiles
                .filter((p) => p.builtIn)
                .map((p) => {
                  const active = p.id === selected?.id;
                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => setSelectedId(p.id)}
                      className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm text-left transition ${
                        active ? 'bg-[#222228] text-white font-medium' : 'text-zinc-300 hover:bg-[#1a1a1f]'
                      }`}
                    >
                      <span className="w-2 h-2 rounded-full bg-sky-400 shrink-0" />
                      <span className="truncate">{p.displayName}</span>
                    </button>
                  );
                })}
            </div>

            {profiles.some((p) => !p.builtIn) && (
              <div className="space-y-1">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400 px-1">
                  CUSTOM
                </div>
                {profiles
                  .filter((p) => !p.builtIn)
                  .map((p) => {
                    const active = p.id === selected?.id;
                    return (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => setSelectedId(p.id)}
                        className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm text-left transition ${
                          active ? 'bg-[#222228] text-white font-medium' : 'text-zinc-300 hover:bg-[#1a1a1f]'
                        }`}
                      >
                        <span className="w-2 h-2 rounded-full bg-emerald-400 shrink-0" />
                        <span className="truncate">{p.displayName}</span>
                      </button>
                    );
                  })}
              </div>
            )}
          </div>

          <div className="p-2 border-t border-[#242428]">
            <button
              type="button"
              onClick={handleNewSubagent}
              className="w-full flex items-center justify-center gap-2 px-3 py-2.5 rounded-lg text-sm font-medium border border-[#2c2c32] hover:bg-[#1f1f24] text-zinc-200 transition"
            >
              <Plus className="w-3.5 h-3.5" />
              New sub-agent
            </button>
          </div>
        </div>

        {/* Right Panel */}
        {selected && (
          <div className={`flex-1 flex flex-col overflow-y-auto p-6 space-y-5 ${cardSurface}`}>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs">
                <span className="px-2 py-0.5 rounded bg-[#222228] text-zinc-300 font-mono text-[11px]">
                  {selected.builtIn ? 'built-in' : 'custom'}
                </span>
                <span className={mutedText}>
                  {selected.builtIn ? 'Built-in profile' : 'Custom profile'}
                </span>
              </div>
              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  onClick={handleDuplicate}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs border border-[#2c2c32] hover:bg-[#1f1f24] text-zinc-200"
                >
                  <Copy className="w-3 h-3" />
                  Duplicate
                </button>
                <SettingsToggle
                  checked={selected.enabled}
                  onChange={(val) => updateSelected({ enabled: val })}
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <div className={`text-xs mb-1 ${mutedText}`}>Sub-agent ID</div>
                <div className="text-sm font-mono font-semibold text-white">{selected.id}</div>
              </div>
              <div>
                <label className={`text-xs block mb-1 ${mutedText}`}>Display name</label>
                <input
                  type="text"
                  value={selected.displayName}
                  onChange={(e) => updateSelected({ displayName: e.target.value })}
                  className="w-full px-3.5 py-2 rounded-lg border border-[#2c2c32] bg-[#121214] text-sm text-white outline-none"
                />
              </div>
            </div>

            <div>
              <label className={`text-xs block mb-1 ${mutedText}`}>Description</label>
              <input
                type="text"
                value={selected.description}
                onChange={(e) => updateSelected({ description: e.target.value })}
                placeholder="Describe what this sub-agent does..."
                className="w-full px-3.5 py-2.5 rounded-lg border border-[#2c2c32] bg-[#121214] text-sm text-white outline-none"
              />
            </div>

            <div>
              <label className={`text-xs block mb-1 ${mutedText}`}>System instructions</label>
              <textarea
                rows={9}
                value={selected.systemInstructions}
                onChange={(e) => updateSelected({ systemInstructions: e.target.value })}
                placeholder="System prompt for this sub-agent..."
                className="w-full px-3.5 py-2.5 rounded-lg border border-[#2c2c32] bg-[#121214] text-sm text-white outline-none resize-none"
              />
            </div>

            <div className="space-y-2">
              <div className={`text-xs ${mutedText}`}>Tools</div>
              <div className="flex flex-wrap gap-4">
                {ALL_TOOLS.map((tool) => (
                  <label key={tool} className="inline-flex items-center gap-2 text-sm text-zinc-200 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={Boolean(selected.tools?.[tool])}
                      onChange={(e) =>
                        updateSelected({
                          tools: { ...selected.tools, [tool]: e.target.checked }
                        })
                      }
                      className="w-4 h-4 rounded border-zinc-600 bg-[#121214]"
                    />
                    <span>{tool}</span>
                  </label>
                ))}
              </div>
            </div>

            <div className="space-y-2">
              <div className={`text-xs ${mutedText}`}>Resources</div>
              <div className="flex flex-wrap gap-4">
                {[
                  { key: 'loadSkills', label: 'Load skills' },
                  { key: 'loadExtensions', label: 'Load extensions' },
                  { key: 'connectMcp', label: 'Connect MCP servers' }
                ].map((res) => (
                  <label key={res.key} className="inline-flex items-center gap-2 text-sm text-zinc-200 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={Boolean(selected.resources?.[res.key])}
                      onChange={(e) =>
                        updateSelected({
                          resources: { ...selected.resources, [res.key]: e.target.checked }
                        })
                      }
                      className="w-4 h-4 rounded border-zinc-600 bg-[#121214]"
                    />
                    <span>{res.label}</span>
                  </label>
                ))}
              </div>
            </div>

            {note && (
              <div className={`text-[11px] pt-1 ${mutedText}`}>
                Note: {note}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
