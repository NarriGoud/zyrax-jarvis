import React, { useEffect, useState } from 'react';
import { Bot, Check, Loader2, RefreshCw } from 'lucide-react';

import { API_BASE_URL } from '../../config/runtime.js';

const API_BASE = API_BASE_URL;

export function PiAgentsView({ darkMode = true }) {
  const [agents, setAgents] = useState([]);
  const [selectedId, setSelectedId] = useState('project');
  const [draft, setDraft] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);
  const [error, setError] = useState(null);

  const loadAgents = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/settings/pi/agents`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      const list = Array.isArray(data.agents) ? data.agents : [];
      setAgents(list);
      const current = list.find((a) => a.id === selectedId) || list[0] || null;
      if (current) {
        setSelectedId(current.id);
        setDraft({ ...current });
      }
    } catch (err) {
      setError(err?.message || 'Failed to load Pi agents');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAgents();
  }, []);

  const selectedAgent = agents.find((a) => a.id === selectedId) || null;

  const handleSelect = (ag) => {
    setSelectedId(ag.id);
    setDraft({ ...ag });
    setSavedNotice(false);
    setError(null);
  };

  const isDirty = Boolean(
    selectedAgent &&
      draft &&
      (draft.systemPrompt !== selectedAgent.systemPrompt ||
        (draft.provider || '') !== (selectedAgent.provider || '') ||
        (draft.model || '') !== (selectedAgent.model || '') ||
        (draft.thinkingLevel || '') !== (selectedAgent.thinkingLevel || ''))
  );

  const handleCancel = () => {
    if (selectedAgent) {
      setDraft({ ...selectedAgent });
      setError(null);
      setSavedNotice(false);
    }
  };

  const handleSave = async () => {
    if (!draft || !selectedAgent || saving) return;
    setSaving(true);
    setError(null);
    setSavedNotice(false);
    try {
      const res = await fetch(`${API_BASE}/settings/pi/agents/${encodeURIComponent(selectedAgent.id)}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          systemPrompt: draft.systemPrompt ?? '',
          provider: draft.provider ?? '',
          model: draft.model ?? '',
          thinkingLevel: draft.thinkingLevel ?? ''
        })
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Save failed (HTTP ${res.status})`);
      }
      const data = await res.json();
      const updated = data.agent;
      setAgents((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
      setDraft({ ...updated });
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 2000);
    } catch (err) {
      setError(err?.message || 'Failed to save agent configuration');
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12 text-xs text-zinc-400 gap-2">
        <Loader2 className="w-4 h-4 animate-spin" />
        Loading Pi agent configurations...
      </div>
    );
  }

  return (
    <div className="flex flex-col md:flex-row gap-4 h-full min-h-[380px]">
      {/* Left Agent List */}
      <div className="w-full md:w-64 shrink-0 space-y-2">
        <div className="flex items-center justify-between px-1 mb-1">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
            Pi Agents
          </span>
          <button
            type="button"
            onClick={loadAgents}
            title="Refresh agents"
            className="p-1 rounded-md text-zinc-400 hover:text-zinc-200 hover:bg-[#222227] transition-colors"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>

        {agents.map((ag) => {
          const active = ag.id === selectedId;
          return (
            <button
              key={ag.id}
              type="button"
              onClick={() => handleSelect(ag)}
              className={`w-full p-3.5 rounded-xl border text-left transition-colors ${
                active
                  ? 'bg-[#222228] border-[#5b9cf6]'
                  : 'bg-[#18181c] border-[#28282e] hover:border-[#34343c]'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-white truncate">
                  <Bot className="w-3.5 h-3.5 text-[#5b9cf6] shrink-0" />
                  <span className="truncate">{ag.name}</span>
                </span>
                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#26262c] text-zinc-300 shrink-0">
                  {ag.scope}
                </span>
              </div>
              <p className="text-xs text-zinc-400 mt-1 line-clamp-2">{ag.description}</p>
              {(ag.provider || ag.model) && (
                <div className="text-[11px] font-mono text-zinc-500 mt-1.5 truncate">
                  {[ag.provider, ag.model].filter(Boolean).join(' / ')}
                </div>
              )}
            </button>
          );
        })}
      </div>

      {/* Right Agent Details & Editor */}
      {draft && (
        <div className="flex-1 min-w-0 rounded-xl border border-[#28282e] bg-[#18181c] p-4 flex flex-col gap-4">
          <div className="flex items-start justify-between gap-3 border-b border-[#28282e] pb-3">
            <div>
              <h3 className="text-sm font-semibold text-white">{draft.name}</h3>
              <p className="text-xs text-zinc-400 mt-0.5 font-mono">{draft.configPath}</p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {savedNotice && (
                <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
                  <Check className="w-3.5 h-3.5" />
                  Saved
                </span>
              )}
              <button
                type="button"
                onClick={handleCancel}
                disabled={!isDirty || saving}
                className="px-3 py-1.5 rounded-lg text-xs font-medium border border-[#303038] text-zinc-300 hover:bg-[#222228] disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSave}
                disabled={!isDirty || saving}
                className="px-3 py-1.5 rounded-lg text-xs font-medium bg-[#5b9cf6] text-white hover:bg-[#4a8be5] disabled:opacity-40 disabled:cursor-not-allowed transition-colors inline-flex items-center gap-1.5"
              >
                {saving && <Loader2 className="w-3 h-3 animate-spin" />}
                Save
              </button>
            </div>
          </div>

          {error && (
            <div className="px-3 py-2 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
              {error}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-[11px] font-medium text-zinc-400 mb-1">Default Provider</label>
              <input
                type="text"
                value={draft.provider || ''}
                onChange={(e) => setDraft((d) => ({ ...d, provider: e.target.value }))}
                placeholder="e.g. google"
                className="w-full px-2.5 py-1.5 rounded-lg bg-[#121215] border border-[#2c2c34] text-xs text-white focus:outline-none focus:border-[#5b9cf6]"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-zinc-400 mb-1">Default Model</label>
              <input
                type="text"
                value={draft.model || ''}
                onChange={(e) => setDraft((d) => ({ ...d, model: e.target.value }))}
                placeholder="e.g. gemini-3.5-flash-lite"
                className="w-full px-2.5 py-1.5 rounded-lg bg-[#121215] border border-[#2c2c34] text-xs text-white focus:outline-none focus:border-[#5b9cf6]"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-zinc-400 mb-1">Thinking Level</label>
              <select
                value={draft.thinkingLevel || ''}
                onChange={(e) => setDraft((d) => ({ ...d, thinkingLevel: e.target.value }))}
                className="w-full px-2.5 py-1.5 rounded-lg bg-[#121215] border border-[#2c2c34] text-xs text-white focus:outline-none focus:border-[#5b9cf6]"
              >
                <option value="">Default</option>
                <option value="off">off</option>
                <option value="minimal">minimal</option>
                <option value="low">low</option>
                <option value="medium">medium</option>
                <option value="high">high</option>
              </select>
            </div>
          </div>

          <div className="flex-1 flex flex-col min-h-[220px]">
            <label className="block text-[11px] font-medium text-zinc-400 mb-1.5">
              System Prompt ({draft.configPath})
            </label>
            <textarea
              value={draft.systemPrompt ?? ''}
              onChange={(e) => setDraft((d) => ({ ...d, systemPrompt: e.target.value }))}
              placeholder="Enter system prompt instructions for this Pi agent..."
              spellCheck={false}
              className="flex-1 w-full min-h-[200px] p-3 rounded-lg bg-[#121215] border border-[#2c2c34] text-xs font-mono text-zinc-100 leading-relaxed resize-y focus:outline-none focus:border-[#5b9cf6]"
            />
          </div>
        </div>
      )}
    </div>
  );
}
