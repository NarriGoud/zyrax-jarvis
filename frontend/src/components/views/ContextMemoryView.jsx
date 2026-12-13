import React, { useState } from 'react';
import { BookOpen, Edit3, Search, Trash2 } from 'lucide-react';
import { SettingsToggle } from '../shared/SettingsToggle.jsx';

export function ContextMemoryView({
  darkMode,
  memories,
  setMemories,
  memoryEnabled,
  setMemoryEnabled,
  indexedFiles,
  selectedModel,
  onStartChatWithContext,
  onBackToWorkspace
}) {
  const [memSearch, setMemSearch] = useState('');
  const [selectedCat, setSelectedCat] = useState('All');
  const [newMemText, setNewMemText] = useState('');
  const [newMemCat, setNewMemCat] = useState('Architecture');
  const [editingId, setEditingId] = useState(null);
  const [editDraft, setEditDraft] = useState('');

  const categories = ['All', 'Architecture', 'Auth & Security', 'Preferences'];

  const filteredMemories = memories.filter((m) => {
    const matchesCat = selectedCat === 'All' || (m.category || 'Architecture') === selectedCat;
    const matchesQuery = m.text.toLowerCase().includes(memSearch.toLowerCase());
    return matchesCat && matchesQuery;
  });

  const handleAddMemory = (e) => {
    e.preventDefault();
    if (!newMemText.trim()) return;
    setMemories((prev) => [{ id: `mem-${Date.now()}`, text: newMemText.trim(), category: newMemCat, updatedAt: 'Just now' }, ...prev]);
    setNewMemText('');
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
                  Manage long-term memory facts and indexed workspace files injected into {selectedModel.name}.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2.5 self-start sm:self-center">
              <div className={`flex items-center gap-2 px-3 py-1.5 rounded-xl border text-xs ${innerSurface}`}>
                <span>Auto-Memory</span>
                <SettingsToggle checked={memoryEnabled} onChange={setMemoryEnabled} />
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

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-5 pt-5 border-t border-[#26262a]">
            <div className={`p-3 rounded-xl border ${innerSurface}`}>
              <div className={`text-[11px] ${mutedText}`}>Stored Memories</div>
              <div className="text-lg font-semibold mt-0.5">{memories.length}</div>
            </div>
            <div className={`p-3 rounded-xl border ${innerSurface}`}>
              <div className={`text-[11px] ${mutedText}`}>Indexed Files</div>
              <div className="text-lg font-semibold mt-0.5">{indexedFiles.length}</div>
            </div>
            <div className={`p-3 rounded-xl border ${innerSurface}`}>
              <div className={`text-[11px] ${mutedText}`}>Context Window</div>
              <div className="text-lg font-semibold mt-0.5">{selectedModel.context}</div>
            </div>
            <div className={`p-3 rounded-xl border ${innerSurface}`}>
              <div className={`text-[11px] ${mutedText}`}>Local Vector Index</div>
              <div className="text-lg font-semibold text-emerald-400 mt-0.5">Synced</div>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className={`lg:col-span-7 p-4 sm:p-5 rounded-2xl border space-y-4 ${cardSurface}`}>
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
                  <option value="Architecture">Architecture</option>
                  <option value="Auth & Security">Auth & Security</option>
                  <option value="Preferences">Preferences</option>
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
                    {editingId === m.id ? (
                      <input
                        autoFocus
                        value={editDraft}
                        onChange={(e) => setEditDraft(e.target.value)}
                        onBlur={() => {
                          if (editDraft.trim()) {
                            setMemories((prev) => prev.map((item) => (item.id === m.id ? { ...item, text: editDraft.trim() } : item)));
                          }
                          setEditingId(null);
                        }}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') {
                            if (editDraft.trim()) {
                              setMemories((prev) => prev.map((item) => (item.id === m.id ? { ...item, text: editDraft.trim() } : item)));
                            }
                            setEditingId(null);
                          }
                        }}
                        className="w-full px-2 py-1 rounded bg-[#18181c] border border-[#5b9cf6] text-xs outline-none"
                      />
                    ) : (
                      <div className="text-xs sm:text-[13px] leading-relaxed">{m.text}</div>
                    )}
                    <div className={`flex items-center gap-2 text-[10px] mt-1.5 ${mutedText}`}>
                      <span className="px-2 py-0.5 rounded bg-indigo-500/10 text-indigo-300">{m.category || 'Architecture'}</span>
                      <span>•</span>
                      <span>{m.updatedAt || 'Saved'}</span>
                    </div>
                  </div>

                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      type="button"
                      onClick={() => {
                        setEditingId(m.id);
                        setEditDraft(m.text);
                      }}
                      className={`p-1.5 rounded-lg hover:bg-zinc-700/40 ${mutedText}`}
                    >
                      <Edit3 className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => setMemories((prev) => prev.filter((item) => item.id !== m.id))}
                      className="p-1.5 rounded-lg hover:bg-rose-500/15 text-zinc-500 hover:text-rose-400"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className={`lg:col-span-5 p-4 sm:p-5 rounded-2xl border space-y-4 ${cardSurface}`}>
            <div>
              <h3 className="text-sm font-semibold">Workspace Context Index</h3>
              <p className={`text-xs mt-0.5 ${mutedText}`}>Launch a session directly with any indexed file pre-attached.</p>
            </div>

            <div className="space-y-2">
              {indexedFiles.map((file) => (
                <div key={file.value} className={`p-3 rounded-xl border flex items-center justify-between gap-2.5 ${innerSurface}`}>
                  <div className="min-w-0">
                    <div className="text-xs font-mono font-semibold truncate">{file.value}</div>
                    <div className={`text-[11px] truncate ${mutedText}`}>{file.description}</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onStartChatWithContext(file)}
                    className="px-2.5 py-1.5 rounded-lg bg-[#24242a] hover:bg-[#5b9cf6] hover:text-[#121214] text-xs font-medium shrink-0 transition-colors"
                  >
                    Ask with file
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
