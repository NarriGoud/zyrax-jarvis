import React, { useState, useEffect } from 'react';
import { Plus, RefreshCw } from 'lucide-react';
import { usePiAgentRuntime } from '../../hooks/usePiAgentRuntime.js';

export function PiSkillsView({ darkMode = true }) {
  const { getPiSkills } = usePiAgentRuntime();
  const [skills, setSkills] = useState([]);
  const [scope, setScope] = useState('global');
  const [searchQuery, setSearchQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [statusNote, setStatusNote] = useState('');

  const loadSkills = async () => {
    try {
      setLoading(true);
      const res = await getPiSkills();
      setSkills(res?.skills || []);
    } catch {
      setSkills([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSkills();
  }, []);

  const mutedText = darkMode ? 'text-[#8e8e93]' : 'text-zinc-500';
  const sidebarSurface = darkMode ? 'bg-[#121214] border-[#242428]' : 'bg-zinc-50 border-zinc-200';
  const cardSurface = darkMode ? 'bg-[#171719] border-[#26262a]' : 'bg-white border-zinc-200';

  return (
    <div className="flex flex-col gap-3">
      <div className="flex h-[calc(85dvh-165px)] min-h-[340px] border rounded-xl overflow-hidden border-[#26262a]">
        {/* Left Sidebar */}
        <div className={`w-64 shrink-0 border-r flex flex-col ${sidebarSurface}`}>
          <div className="flex-1 overflow-y-auto p-3 space-y-1">
            {loading ? (
              <div className={`text-xs ${mutedText}`}>Loading skills...</div>
            ) : skills.length === 0 ? (
              <div className={`text-xs ${mutedText}`}>No skills found</div>
            ) : (
              skills.map((s) => (
                <div
                  key={`${s.scope}-${s.name}`}
                  className="px-2.5 py-2 rounded-lg text-xs text-zinc-200 bg-[#1c1c21] flex items-center justify-between"
                >
                  <span className="truncate font-medium">{s.name}</span>
                  <span className="text-[10px] text-zinc-500 uppercase">{s.scope}</span>
                </div>
              ))
            )}
          </div>
          <div className="p-2 border-t border-[#242428]">
            <button
              type="button"
              onClick={() => setSearchQuery('')}
              className="w-full flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs border border-[#2c2c32] hover:bg-[#1f1f24] text-sky-400 transition"
            >
              <Plus className="w-3.5 h-3.5" />
              Add skill
            </button>
          </div>
        </div>

        {/* Right Panel */}
        <div className={`flex-1 flex flex-col overflow-y-auto p-5 space-y-4 ${cardSurface}`}>
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Add skill</h3>
            <a
              href="https://skills.sh"
              target="_blank"
              rel="noreferrer"
              className="text-xs text-sky-400 hover:underline"
            >
              skills.sh
            </a>
          </div>

          <div className="flex items-center gap-3">
            <div className="inline-flex rounded-lg border border-[#2c2c32] bg-[#121214] p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setScope('global')}
                className={`px-3 py-1 rounded-md transition ${
                  scope === 'global' ? 'bg-[#2a2a30] text-white font-medium' : 'text-zinc-400'
                }`}
              >
                global
              </button>
              <button
                type="button"
                onClick={() => setScope('project')}
                className={`px-3 py-1 rounded-md transition ${
                  scope === 'project' ? 'bg-[#2a2a30] text-white font-medium' : 'text-zinc-400'
                }`}
              >
                project
              </button>
            </div>
            <span className={`text-xs font-mono ${mutedText}`}>
              {scope === 'global' ? '~/.pi/agent/skills/' : '.pi/skills/'}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="e.g. react, testing, deploy"
              className="flex-1 px-3 py-2 rounded-lg border border-[#2c2c32] bg-[#121214] text-xs text-white placeholder-zinc-500 outline-none"
            />
            <button
              type="button"
              onClick={() =>
                setStatusNote(
                  searchQuery.trim()
                    ? `Skill search/install is managed via Pi CLI (\`pi install\`).`
                    : 'Enter a keyword to search skills.'
                )
              }
              className="px-4 py-2 rounded-lg text-xs font-medium bg-sky-500/20 text-sky-300 border border-sky-500/30 hover:bg-sky-500/30 transition"
            >
              Search
            </button>
          </div>

          {statusNote && (
            <div className="px-3 py-2 rounded-lg text-xs bg-[#121214] border border-[#2c2c32] text-zinc-300">
              {statusNote}
            </div>
          )}

          <div className="mt-auto pt-3 border-t border-[#242428] flex justify-end">
            <button
              type="button"
              onClick={loadSkills}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs border border-[#2c2c32] hover:bg-[#1f1f24] text-zinc-300"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Refresh
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
