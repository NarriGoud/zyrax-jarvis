import React, { useState, useEffect } from 'react';
import { Plus, RefreshCw } from 'lucide-react';
import { usePiAgentRuntime } from '../../hooks/usePiAgentRuntime.js';

const MCP_FORMATS = [
  { label: 'a URL', example: 'https://mcp.example.com/mcp' },
  { label: 'a command line', example: 'npx -y @modelcontextprotocol/server-everything' },
  { label: 'pi mcp add', example: 'pi mcp add docs --url https://mcp.example.com/mcp' },
  { label: 'claude mcp add', example: 'claude mcp add --transport http docs https://mcp.example.com/mcp' },
  { label: 'claude mcp add-json', example: 'claude mcp add-json docs \'{"type":"http","url":"https://mcp.example.com/mcp"}\'' },
  { label: 'codex mcp add', example: 'codex mcp add fetch -- uvx mcp-server-fetch' },
  { label: 'gemini mcp add', example: 'gemini mcp add --transport http docs https://mcp.example.com/mcp' },
  { label: 'code --add-mcp', example: 'code --add-mcp \'{"name":"fetch","command":"uvx","args":["mcp-server-fetch"]}\'' },
  { label: 'an mcpServers config (Claude, Cursor, Gemini...)', example: '{ "mcpServers": { "fetch": { "command": "uvx", "args": ["mcp-server-fetch"] } } }' },
  { label: 'a VS Code mcp.json', example: '{ "servers": { "docs": { "type": "http", "url": "https://mcp.example.com/mcp" } } }' },
  { label: 'Zed settings', example: '{ "context_servers": { "fetch": { "command": "uvx", "args": ["mcp-server-fetch"] } } }' },
  { label: 'an opencode config', example: '{ "mcp": { "docs": { "type": "remote", "url": "https://mcp.example.com/mcp" } } }' },
  { label: "one server's JSON", example: '{ "type": "http", "url": "https://mcp.example.com/mcp" }' },
  { label: 'servers by name (JSON)', example: '{ "fetch": { "command": "uvx", "args": ["mcp-server-fetch"] } }' },
  { label: 'an MCP registry server.json', example: '{ "name": "com.example/docs", "version": "1.0.0", "remotes": [{ "type": "streamable-http", "url": "https://mcp.example.com/mcp" }] }' },
  { label: 'a Cursor install link', example: 'cursor://anysphere.cursor-deeplink/mcp/install?name=fetch&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJtY3Atc2VydmVyLWZldGNoIl19' },
  { label: 'a VS Code install link', example: 'vscode:mcp/install?%7B%22name%22%3A%22fetch%22%2C%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22mcp-server-fetch%22%5D%7D' },
  { label: 'a Visual Studio install link', example: 'vsweb+mcp://install?%7B%22name%22%3A%22fetch%22%2C%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22mcp-server-fetch%22%5D%7D' },
  { label: 'a GitHub Copilot app link', example: 'ghapp://mcp/install?%7B%22name%22%3A%22fetch%22%2C%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22mcp-server-fetch%22%5D%7D' }
];

export function PiMcpView({ darkMode = true }) {
  const { getPiMcp } = usePiAgentRuntime();
  const [servers, setServers] = useState([]);
  const [paths, setPaths] = useState({ project: '.pi/mcp.json', global: '~/.pi/agent/mcp.json' });
  const [scope, setScope] = useState('global');
  const [serverInput, setServerInput] = useState('');
  const [selectedServer, setSelectedServer] = useState(null);
  const [statusNote, setStatusNote] = useState('');

  const loadMcp = async () => {
    try {
      const res = await getPiMcp();
      setServers(res?.servers || []);
      if (res?.project_path || res?.global_path) {
        setPaths({
          project: res.project_path || '.pi/mcp.json',
          global: res.global_path || '~/.pi/agent/mcp.json'
        });
      }
    } catch {
      setServers([]);
    }
  };

  useEffect(() => {
    loadMcp();
  }, []);

  const projectServers = servers.filter((s) => s.scope === 'project');
  const globalServers = servers.filter((s) => s.scope === 'global');
  const enabledCount = servers.filter((s) => s.enabled).length;

  const mutedText = darkMode ? 'text-[#8e8e93]' : 'text-zinc-500';
  const sidebarSurface = darkMode ? 'bg-[#121214] border-[#242428]' : 'bg-zinc-50 border-zinc-200';
  const cardSurface = darkMode ? 'bg-[#171719] border-[#26262a]' : 'bg-white border-zinc-200';

  return (
    <div className="flex flex-col gap-3">
      <div className="flex h-[calc(85dvh-165px)] min-h-[340px] border rounded-xl overflow-hidden border-[#26262a]">
        {/* Left Sidebar */}
        <div className={`w-64 shrink-0 border-r flex flex-col ${sidebarSurface}`}>
          <div className="flex-1 overflow-y-auto p-3 space-y-4">
            <div className="flex items-center justify-between text-xs">
              <span className="flex items-center gap-2 text-zinc-200 font-medium">
                <span className="w-2 h-2 rounded-full bg-sky-400" />
                Code mode
              </span>
              <span className={mutedText}>Automatic</span>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-[11px] font-semibold uppercase text-zinc-400">
                <span>PROJECT</span>
                <span>{projectServers.length}/{projectServers.length}</span>
              </div>
              {projectServers.length === 0 ? (
                <div className={`text-xs ${mutedText}`}>None</div>
              ) : (
                projectServers.map((s) => (
                  <button
                    key={`p-${s.name}`}
                    type="button"
                    onClick={() => setSelectedServer(s)}
                    className={`w-full flex items-center gap-2 px-2.5 py-2 rounded-lg text-xs text-left transition ${
                      selectedServer?.name === s.name && selectedServer?.scope === 'project'
                        ? 'bg-[#222228] text-white font-medium'
                        : 'text-zinc-300 hover:bg-[#1a1a1f]'
                    }`}
                  >
                    <span className="w-2 h-2 rounded-full bg-sky-400 shrink-0" />
                    <span className="truncate">{s.name}</span>
                  </button>
                ))
              )}
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-[11px] font-semibold uppercase text-zinc-400">
                <span>GLOBAL</span>
                <span>{globalServers.length}/{globalServers.length}</span>
              </div>
              {globalServers.length === 0 ? (
                <div className={`text-xs ${mutedText}`}>None</div>
              ) : (
                globalServers.map((s) => (
                  <button
                    key={`g-${s.name}`}
                    type="button"
                    onClick={() => setSelectedServer(s)}
                    className={`w-full flex items-center gap-2 px-2.5 py-2 rounded-lg text-xs text-left transition ${
                      selectedServer?.name === s.name && selectedServer?.scope === 'global'
                        ? 'bg-[#222228] text-white font-medium'
                        : 'text-zinc-300 hover:bg-[#1a1a1f]'
                    }`}
                  >
                    <span className="w-2 h-2 rounded-full bg-sky-400 shrink-0" />
                    <span className="truncate">{s.name}</span>
                  </button>
                ))
              )}
            </div>
          </div>

          <div className="p-2 border-t border-[#242428]">
            <button
              type="button"
              onClick={() => {
                setSelectedServer(null);
                setServerInput('');
              }}
              className="w-full flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs border border-[#2c2c32] hover:bg-[#1f1f24] text-sky-400 transition"
            >
              <Plus className="w-3.5 h-3.5" />
              Add MCP
            </button>
          </div>
        </div>

        {/* Right Panel */}
        {selectedServer ? (
          <div className={`flex-1 flex flex-col overflow-y-auto p-6 space-y-5 ${cardSurface}`}>
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="px-2 py-0.5 rounded bg-[#222228] text-zinc-300 font-mono text-[11px]">
                  {selectedServer.scope}
                </span>
                <h3 className="text-sm font-semibold text-white">{selectedServer.name}</h3>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setStatusNote(`Connection test for ${selectedServer.name} is managed by Pi runtime.`)}
                  className="px-3 py-1.5 rounded-lg text-xs border border-[#2c2c32] hover:bg-[#1f1f24] text-zinc-200"
                >
                  Test connection
                </button>
                <button
                  type="button"
                  onClick={() => setStatusNote(`To remove ${selectedServer.name}, run \`pi mcp remove ${selectedServer.name}\`.`)}
                  className="px-3 py-1.5 rounded-lg text-xs border border-red-500/30 bg-red-500/10 text-red-400 hover:bg-red-500/20"
                >
                  Remove
                </button>
              </div>
            </div>

            <div className="grid grid-cols-[120px_1fr] gap-y-4 text-xs items-start">
              <span className={mutedText}>Status</span>
              <div>
                <div className="text-sky-400 font-medium">{selectedServer.enabled ? 'On' : 'Off'}</div>
                <div className={mutedText}>Configured in {selectedServer.scope} mcp.json</div>
              </div>

              <span className={mutedText}>Command</span>
              <div className="font-mono text-zinc-200 break-all">{selectedServer.command || '—'}</div>

              <span className={mutedText}>Tools</span>
              <div className="text-zinc-200">{selectedServer.exposure || 'Code mode (default)'}</div>

              <span className={mutedText}>File</span>
              <div className="font-mono text-zinc-300 break-all">
                {selectedServer.scope === 'global' ? paths.global : paths.project}
              </div>
            </div>

            {statusNote && (
              <div className="px-3 py-2 rounded-lg text-xs bg-[#121214] border border-[#2c2c32] text-zinc-300">
                {statusNote}
              </div>
            )}

            <div className="mt-auto pt-3 border-t border-[#242428] flex items-center justify-between">
              <span className={`text-xs ${mutedText}`}>
                {enabledCount} of {servers.length} servers turned on
              </span>
              <button
                type="button"
                onClick={loadMcp}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs border border-[#2c2c32] hover:bg-[#1f1f24] text-zinc-300"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                Refresh
              </button>
            </div>
          </div>
        ) : (
        <div className={`flex-1 flex flex-col overflow-y-auto p-5 space-y-4 ${cardSurface}`}>
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-white">Add MCP</h3>
            <div className="flex items-center gap-3 text-xs text-sky-400">
              <a href="https://glama.ai/mcp/servers" target="_blank" rel="noreferrer" className="hover:underline">glama.ai</a>
              <a href="https://smithery.ai" target="_blank" rel="noreferrer" className="hover:underline">smithery.ai</a>
              <a href="https://mcp.so" target="_blank" rel="noreferrer" className="hover:underline">mcp.so</a>
              <a href="https://registry.modelcontextprotocol.io" target="_blank" rel="noreferrer" className="hover:underline">MCP Registry</a>
              <a href="https://github.com/mcp" target="_blank" rel="noreferrer" className="hover:underline">github.com/mcp</a>
            </div>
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
            <span className={`text-xs font-mono truncate ${mutedText}`}>
              {scope === 'global' ? paths.global : paths.project}
            </span>
          </div>

          <div className="space-y-1.5">
            <label className={`text-xs ${mutedText}`}>Server to add</label>
            <textarea
              rows={4}
              value={serverInput}
              onChange={(e) => setServerInput(e.target.value)}
              placeholder={'https://mcp.example.com/mcp\nnpx -y @scope/server\nclaude mcp add ...\n{ "mcpServers": { ... } }'}
              className="w-full px-3 py-2 rounded-lg border border-[#2c2c32] bg-[#121214] text-xs font-mono text-white placeholder-zinc-500 outline-none resize-none"
            />
            <div className="flex justify-end pt-1">
              <button
                type="button"
                onClick={() =>
                  setStatusNote(
                    serverInput.trim()
                      ? `To add this MCP server, run \`pi mcp add ...\` or update ${scope === 'global' ? paths.global : paths.project}.`
                      : 'Enter an MCP server URL, command, or JSON config.'
                  )
                }
                className="px-4 py-1.5 rounded-lg text-xs font-medium bg-sky-500/20 text-sky-300 border border-sky-500/30 hover:bg-sky-500/30 transition"
              >
                Add
              </button>
            </div>
          </div>

          {statusNote && (
            <div className="px-3 py-2 rounded-lg text-xs bg-[#121214] border border-[#2c2c32] text-zinc-300">
              {statusNote}
            </div>
          )}

          <div className="space-y-2">
            <div className={`text-xs ${mutedText}`}>Supported formats (click one to fill in an example)</div>
            {MCP_FORMATS.map((f) => (
              <button
                key={f.label}
                type="button"
                onClick={() => setServerInput(f.example)}
                className="w-full text-left px-3 py-2 rounded-lg border border-[#242428] bg-[#121214] hover:border-[#34343c] text-xs flex items-center gap-4 transition"
              >
                <span className="w-36 shrink-0 text-zinc-400">{f.label}</span>
                <span className="font-mono text-zinc-200 truncate">{f.example}</span>
              </button>
            ))}
          </div>

          <div className="mt-auto pt-3 border-t border-[#242428] flex items-center justify-between">
            <span className={`text-xs ${mutedText}`}>
              {enabledCount} of {servers.length} servers turned on
            </span>
            <button
              type="button"
              onClick={loadMcp}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs border border-[#2c2c32] hover:bg-[#1f1f24] text-zinc-300"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Refresh
            </button>
          </div>
        </div>
        )}
      </div>
    </div>
  );
}
