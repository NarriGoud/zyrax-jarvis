import React, { useState, useEffect } from 'react';
import { BookOpen, Search, Trash2 } from 'lucide-react';
import { SettingsToggle } from '../shared/SettingsToggle.jsx';
import { usePiAgentRuntime } from '../../hooks/usePiAgentRuntime.js';

const MEMORY_CATEGORIES = ['preference', 'fact', 'decision', 'project_state', 'identity', 'other'];

export function ContextMemoryView({
  darkMode,
  memories,
  setMemories,
  memoryEnabled,
  setMemoryEnabled,
  indexedFiles = [],
  selectedModel,
  onStartChatWithContext,
  onBackToWorkspace
}) {
  const { getMemories, searchMemories, saveMemory, deleteMemory } = usePiAgentRuntime();
  const [memSearch, setMemSearch] = useState('');
  const [selectedCat, setSelectedCat] = useState('All');
  const [newMemText, setNewMemText] = useState('');
  const [newMemCat, setNewMemCat] = useState('fact');
  const [statusNote, setStatusNote] = useState('');

  const categories = Array.from(
    new Set([
      'All',
      ...MEMORY_CATEGORIES,
      ...memories.map((m) => m.category).filter(Boolean)
    ])
  );

  useEffect(() => {
    let cancelled = false;
    const runSearch = async () => {
      try {
        const res = memSearch.trim() || selectedCat !== 'All'
          ? await searchMemories(memSearch.trim(), selectedCat)
          : await getMemories();
        if (!cancelled && Array.isArray(res?.memories)) {
          setMemories(res.memories);
        }
      } catch {
        // Keep current list on transient error
      }
    };
    runSearch();
    return () => {
      cancelled = true;
    };
  }, [memSearch, selectedCat, searchMemories, getMemories, setMemories]);

  const filteredMemories = memories;

  const handleAddMemory = async (e) => {
    e.preventDefault();
    if (!newMemText.trim()) return;
    try {
      setStatusNote('');
      const res = await saveMemory({ content: newMemText.trim(), category: newMemCat });
      setNewMemText('');
      setStatusNote(res?.status === 'updated_duplicate' ? 'Updated existing similar memory.' : 'Memory saved.');
      const refreshed = await getMemories();
      if (Array.isArray(refreshed?.memories)) setMemories(refreshed.memories);
    } catch (err) {
      setStatusNote(err?.message || 'Failed to save memory');
    }
  };

  const handleDeleteMemory = async (memoryId) => {
    if (!window.confirm('Delete this memory permanently?')) return;
    try {
      setStatusNote('');
      await deleteMemory(memoryId);
      const refreshed = await getMemories();
      if (Array.isArray(refreshed?.memories)) setMemories(refreshed.memories);
    } catch (err) {
      setStatusNote(err?.message || 'Failed to delete memory');
    }
  };

  const cardSurface = darkMode ? 'bg-[#171719] border-[#26262a]' : 'bg-white border-zinc-200 shadow-xs';
  const innerSurface = darkMode ? 'bg-[#121214] border-[#242428]' : 'bg-zinc-50 border-zinc-200';
  const mutedText = darkMode ? 'text-[#8e8e93]' : 'text-zinc-500';

  return (
    <div className="flex-1 overflow-y-auto px-3.5 sm:px-6 py-5 sm:py-7">
      <div className="max-w-5xl mx-auto space-y-5 sm:space-y-6">
        <div className={`p-4 sm:p-6 rounded-2xl border ${cardSurface}`}>
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="flex items-start gap-3.5">
              <div className="w-10 h-10 rounded-xl bg-indigo-500/15 text-indigo-400 flex items-center justify-center shrink-0 mt-0.5">
                <BookOpen className="w-5 h-5" />
              </div>
              <div>
                <h2 className="text-base sm:text-lg font-semibold tracking-tight">Context & Persistent Memory</h2>
                <p className={`text-xs sm:text-[13px] mt-1 ${mutedText}`}>
                  Manage persistent long-term memories stored in ZYRAX.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2.5 self-start sm:self-center">
              <div className={`flex items-center gap-2 px-3 py-1.5 rounded-xl border text-xs ${innerSurface}`} title="Automatic memory extraction is not implemented">
                <span>Auto-Memory (Not implemented)</span>
                <SettingsToggle checked={false} onChange={() => {}} />
              </div>
              <button
                type="button"
                onClick={onBackToWorkspace}
                className="px-3.5 py-1.5 rounded-xl bg-[#5b9cf6] hover:bg-[#4b8ce8] text-[#121214] text-xs font-semibold transition-colors"
              >
                Back to Chat
              </button>
            </div>
          </div>

          <div className="mt-5 pt-5 border-t border-[#26262a]">
            <div className={`inline-flex items-center gap-3 px-4 py-2.5 rounded-xl border ${innerSurface}`}>
              <div className={`text-xs ${mutedText}`}>Stored Memories</div>
              <div className="text-lg font-semibold">{memories.length}</div>
            </div>
          </div>
        </div>

        <div className={`p-4 sm:p-5 rounded-2xl border space-y-4 ${cardSurface}`}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold">Persistent Memories</h3>
              <div className="flex items-center gap-1 overflow-x-auto no-scrollbar">
                {categories.map((cat) => (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setSelectedCat(cat)}
                    className={`px-2.5 py-1 rounded-lg text-[11px] font-medium transition-colors whitespace-nowrap ${
                      selectedCat === cat ? 'bg-[#5b9cf6] text-[#121214]' : `${innerSurface} ${mutedText}`
                    }`}
                  >
                    {cat}
                  </button>
                ))}
              </div>
            </div>

            <form onSubmit={handleAddMemory} className="flex flex-col sm:flex-row gap-2">
              <input
                type="text"
                value={newMemText}
                onChange={(e) => setNewMemText(e.target.value)}
                placeholder="Teach Jarvis a new rule or preference..."
                className={`flex-1 px-3 py-2 rounded-xl border text-xs outline-none ${innerSurface}`}
              />
              <div className="flex gap-2">
                <select value={newMemCat} onChange={(e) => setNewMemCat(e.target.value)} className={`px-2.5 py-2 rounded-xl border text-xs outline-none ${innerSurface}`}>
                  {MEMORY_CATEGORIES.map((cat) => (
                    <option key={cat} value={cat}>{cat}</option>
                  ))}
                </select>
                <button type="submit" className="px-3.5 py-2 rounded-xl bg-[#26262b] hover:bg-[#323238] text-white text-xs font-medium shrink-0">
                  Save
                </button>
              </div>
            </form>

            <div className="relative">
              <Search className={`w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 ${mutedText}`} />
              <input
                type="text"
                value={memSearch}
                onChange={(e) => setMemSearch(e.target.value)}
                placeholder="Filter stored memories..."
                className={`w-full pl-8 pr-3 py-1.5 rounded-xl border text-xs outline-none ${innerSurface}`}
              />
            </div>

            <div className="space-y-2">
              {filteredMemories.map((m) => (
                <div key={m.id} className={`p-3 rounded-xl border flex items-start justify-between gap-3 ${innerSurface}`}>
                  <div className="min-w-0 flex-1">
                    <div className="text-xs sm:text-[13px] leading-relaxed">{m.content || m.text}</div>
                    <div className={`flex items-center gap-2 text-[10px] mt-1.5 ${mutedText}`}>
                      <span className="px-2 py-0.5 rounded bg-indigo-500/10 text-indigo-300">{m.category || 'fact'}</span>
                      <span>•</span>
                      <span>{m.updated_at || m.created_at || m.updatedAt || 'Saved'}</span>
                      {typeof m.confidence === 'number' && (
                        <>
                          <span>•</span>
                          <span>conf {m.confidence}</span>
                        </>
                      )}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleDeleteMemory(m.id)}
                    className="p-1.5 rounded-lg hover:bg-rose-500/15 text-zinc-500 hover:text-rose-400 shrink-0"
                    title="Delete memory"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
        </div>
      </div>
    </div>
  );
}
