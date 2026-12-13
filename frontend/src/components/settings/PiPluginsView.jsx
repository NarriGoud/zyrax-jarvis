import React, { useState, useEffect } from 'react';
import { Plus, RefreshCw } from 'lucide-react';
import { usePiAgentRuntime } from '../../hooks/usePiAgentRuntime.js';

const PLUGIN_EXAMPLES = [
  'npm:@scope/pi-plugin',
  'git:https://github.com/user/repo',
  '/absolute/path/to/plugin'
];

export function PiPluginsView({ darkMode = true }) {
  const { getPiPlugins } = usePiAgentRuntime();
  const [plugins, setPlugins] = useState([]);
  const [scope, setScope] = useState('global');
  const [source, setSource] = useState('');
  const [loading, setLoading] = useState(true);
  const [statusNote, setStatusNote] = useState('');

  const loadPlugins = async () => {
    try {
      setLoading(true);
      const res = await getPiPlugins();
      setPlugins(res?.plugins || []);
    } catch {
      setPlugins([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPlugins();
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
              <div className={`text-xs ${mutedText}`}>Loading plugins...</div>
            ) : plugins.length === 0 ? (
              <div className={`text-xs ${mutedText}`}>No plugins configured</div>
            ) : (
              plugins.map((p) => (
                <div
                  key={`${p.scope}-${p.name}`}
                  className="px-2.5 py-2 rounded-lg text-xs text-zinc-200 bg-[#1c1c21] flex items-center justify-between"
                >
                  <span className="truncate font-medium">{p.name}</span>
                  <span className="text-[10px] text-zinc-500 uppercase">{p.scope}</span>
                </div>
              ))
            )}
          </div>
          <div className="p-2 border-t border-[#242428]">
            <button
              type="button"
              onClick={() => setSource('')}
              className="w-full flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs border border-[#2c2c32] hover:bg-[#1f1f24] text-sky-400 transition"
            >
              <Plus className="w-3.5 h-3.5" />
              Add plugin
            </button>
          </div>
        </div>

        {/* Right Panel */}
        <div className={`flex-1 flex flex-col overflow-y-auto p-5 space-y-4 ${cardSurface}`}>
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Add plugin</h3>
            <a
              href="https://pi.dev/packages"
              target="_blank"
              rel="noreferrer"
              className="text-xs text-sky-400 hover:underline"
            >
              pi.dev/packages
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
              {scope === 'global' ? '~/.pi/agent/{npm,git}' : '.pi/{npm,git}'}
            </span>
          </div>

          <div className="space-y-1.5">
            <label className={`text-xs ${mutedText}`}>Source</label>
            <input
              type="text"
              value={source}
              onChange={(e) => setSource(e.target.value)}
              placeholder="npm:@scope/package"
              className="w-full px-3 py-2 rounded-lg border border-[#2c2c32] bg-[#121214] text-xs font-mono text-white placeholder-zinc-500 outline-none"
            />
            <div className="flex justify-end pt-1">
              <button
                type="button"
                onClick={() =>
                  setStatusNote(
                    source.trim()
                      ? `To install \`${source.trim()}\`, run \`pi install ${source.trim()}\` in your terminal.`
                      : 'Enter a package source to install.'
                  )
                }
                className="px-4 py-1.5 rounded-lg text-xs font-medium bg-sky-500/20 text-sky-300 border border-sky-500/30 hover:bg-sky-500/30 transition"
              >
                Install
              </button>
            </div>
          </div>

          {statusNote && (
            <div className="px-3 py-2 rounded-lg text-xs bg-[#121214] border border-[#2c2c32] text-zinc-300">
              {statusNote}
            </div>
          )}

          <div className="space-y-2">
            <div className={`text-xs ${mutedText}`}>Examples</div>
            {PLUGIN_EXAMPLES.map((ex) => (
              <button
                key={ex}
                type="button"
                onClick={() => setSource(ex)}
                className="w-full text-left px-3 py-2 rounded-lg border border-[#242428] bg-[#121214] hover:border-[#34343c] text-xs font-mono text-zinc-300 transition"
              >
                {ex}
              </button>
            ))}
          </div>

          <div className="mt-auto pt-3 border-t border-[#242428] flex items-center justify-between">
            <span className={`text-xs ${mutedText}`}>
              {plugins.length} ext · 0 skills · 0 prompts · 0 themes
            </span>
            <button
              type="button"
              onClick={loadPlugins}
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
