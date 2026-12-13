import React from 'react';
import { Activity, Cpu, Monitor, RefreshCw } from 'lucide-react';
import { WaveformIcon } from '../../icons/CustomIcons.jsx';

const DEFAULT_SYSTEM_METRICS = {
  cpuPercent: 0,
  cpuModel: '—',
  cpuThreads: '0 Cores / 0 Threads',
  ramUsedGb: 0,
  ramTotalGb: 0,
  ramSpec: '—',
  gpuPercent: 0,
  vramUsedGb: 0,
  vramTotalGb: 0,
  gpuSpec: '—',
  diskUsedGb: 0,
  diskTotalGb: 0,
  diskSpec: '—',
  audioLatencyMs: 0,
  jarvisRssMb: 0,
  piHeapMb: 0,
  vectorIndexMb: 0,
  osName: '—',
  kernelArch: '—',
  hostname: '—',
  gpuDriver: '—',
  uptime: '0d 0h 0m'
};

export function SystemTelemetryView({
  darkMode,
  metrics = DEFAULT_SYSTEM_METRICS,
  connectedNodes = [],
  services,
  onToggleService,
  onRestartService,
  mcpServers,
  selectedModel,
  whisperModel,
  piperVoice,
  onBackToWorkspace
}) {
  const m = { ...DEFAULT_SYSTEM_METRICS, ...metrics };

  const onlineServicesCount =
    services.filter((s) => s.status === 'online').length +
    mcpServers.filter((mcp) => mcp.enabled).length;
  const totalServicesCount = services.length + mcpServers.length;
  const totalJarvisMb = m.jarvisRssMb + m.piHeapMb + m.vectorIndexMb;

  const cardSurface = darkMode ? 'bg-[#171719] border-[#26262a]' : 'bg-white border-zinc-200 shadow-xs';
  const innerSurface = darkMode ? 'bg-[#121214] border-[#242428]' : 'bg-zinc-50 border-zinc-200';
  const mutedText = darkMode ? 'text-[#8e8e93]' : 'text-zinc-500';

  const ramPercent = m.ramTotalGb > 0 ? Math.round((m.ramUsedGb / m.ramTotalGb) * 100) : 0;
  const vramPercent = m.vramTotalGb > 0 ? Math.round((m.vramUsedGb / m.vramTotalGb) * 100) : 0;
  const diskPercent = m.diskTotalGb > 0 ? Math.round((m.diskUsedGb / m.diskTotalGb) * 100) : 0;
  const hasTelemetry = m.ramTotalGb > 0 || m.cpuPercent > 0 || onlineServicesCount > 0;

  return (
    <div className="flex-1 overflow-y-auto px-3.5 sm:px-6 py-5 sm:py-7">
      <div className="max-w-5xl mx-auto space-y-5 sm:space-y-6">
        <div className={`p-4 sm:p-6 rounded-2xl border ${cardSurface}`}>
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="flex items-start gap-3.5">
              <div className="w-10 h-10 rounded-xl bg-sky-500/15 text-sky-400 flex items-center justify-center shrink-0 mt-0.5">
                <Activity className="w-5 h-5" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-base sm:text-lg font-semibold tracking-tight">System & Jarvis Telemetry</h2>
                  <span
                    className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-mono border ${
                      hasTelemetry
                        ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
                        : 'bg-zinc-800/80 text-zinc-400 border-zinc-700'
                    }`}
                  >
                    <span className={`w-1.5 h-1.5 rounded-full ${hasTelemetry ? 'bg-emerald-400' : 'bg-zinc-500'}`} />
                    {hasTelemetry ? 'TELEMETRY ACTIVE' : 'AWAITING TELEMETRY'}
                  </span>
                </div>
                <p className={`text-xs sm:text-[13px] mt-1 ${mutedText}`}>
                  Desktop hardware utilization, OS specs, connected nodes, and local Pipecat / Pi Runtime services.
                </p>
              </div>
            </div>

            <button
              type="button"
              onClick={onBackToWorkspace}
              className="self-start sm:self-center px-3.5 py-1.5 rounded-xl bg-[#5b9cf6] hover:bg-[#4b8ce8] text-[#121214] text-xs font-semibold transition-colors"
            >
              Back to Workspace
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 mt-5 pt-5 border-t border-[#26262a]">
            <div className={`p-3.5 rounded-xl border ${innerSurface}`}>
              <div className="flex items-center justify-between text-xs">
                <span className={mutedText}>CPU Load</span>
                <span className="font-mono font-semibold text-sky-400">{m.cpuPercent}%</span>
              </div>
              <div className="text-base font-semibold mt-1">{m.cpuModel}</div>
              <div className="w-full h-1.5 rounded-full bg-zinc-800 mt-2.5 overflow-hidden">
                <div className="h-full bg-sky-400 transition-all duration-300" style={{ width: `${m.cpuPercent}%` }} />
              </div>
              <div className={`text-[10px] font-mono mt-1.5 ${mutedText}`}>{m.cpuThreads}</div>
            </div>

            <div className={`p-3.5 rounded-xl border ${innerSurface}`}>
              <div className="flex items-center justify-between text-xs">
                <span className={mutedText}>System RAM</span>
                <span className="font-mono font-semibold text-indigo-400">{ramPercent}%</span>
              </div>
              <div className="text-base font-semibold mt-1">
                {m.ramUsedGb} / {m.ramTotalGb} GB
              </div>
              <div className="w-full h-1.5 rounded-full bg-zinc-800 mt-2.5 overflow-hidden">
                <div className="h-full bg-indigo-400 transition-all duration-300" style={{ width: `${ramPercent}%` }} />
              </div>
              <div className={`text-[10px] font-mono mt-1.5 ${mutedText}`}>{m.ramSpec}</div>
            </div>

            <div className={`p-3.5 rounded-xl border ${innerSurface}`}>
              <div className="flex items-center justify-between text-xs">
                <span className={mutedText}>GPU & VRAM</span>
                <span className="font-mono font-semibold text-emerald-400">{m.gpuPercent}%</span>
              </div>
              <div className="text-base font-semibold mt-1">
                {m.vramUsedGb} / {m.vramTotalGb} GB
              </div>
              <div className="w-full h-1.5 rounded-full bg-zinc-800 mt-2.5 overflow-hidden">
                <div className="h-full bg-emerald-400 transition-all duration-300" style={{ width: `${vramPercent}%` }} />
              </div>
              <div className={`text-[10px] font-mono mt-1.5 ${mutedText}`}>{m.gpuSpec}</div>
            </div>

            <div className={`p-3.5 rounded-xl border ${innerSurface}`}>
              <div className="flex items-center justify-between text-xs">
                <span className={mutedText}>NVMe Workspace</span>
                <span className="font-mono font-semibold text-amber-400">{diskPercent}%</span>
              </div>
              <div className="text-base font-semibold mt-1">
                {m.diskUsedGb} / {m.diskTotalGb} GB
              </div>
              <div className="w-full h-1.5 rounded-full bg-zinc-800 mt-2.5 overflow-hidden">
                <div className="h-full bg-amber-400 transition-all duration-300" style={{ width: `${diskPercent}%` }} />
              </div>
              <div className={`text-[10px] font-mono mt-1.5 ${mutedText}`}>{m.diskSpec}</div>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className={`lg:col-span-5 p-4 sm:p-5 rounded-2xl border space-y-3.5 ${cardSurface}`}>
            <div className="flex items-center gap-2">
              <Monitor className="w-4 h-4 text-sky-400" />
              <h3 className="text-sm font-semibold">Desktop OS Details</h3>
            </div>

            <div className="space-y-2 text-xs">
              {[
                { label: 'Operating System', value: m.osName },
                { label: 'Kernel & Arch', value: m.kernelArch },
                { label: 'Hostname', value: m.hostname },
                { label: 'GPU Driver', value: m.gpuDriver },
                { label: 'System Uptime', value: m.uptime }
              ].map((row) => (
                <div key={row.label} className={`px-3 py-2 rounded-xl border flex items-center justify-between gap-2 ${innerSurface}`}>
                  <span className={mutedText}>{row.label}</span>
                  <span className="font-mono font-medium text-right">{row.value}</span>
                </div>
              ))}
            </div>

            <div className={`p-3 rounded-xl border flex items-center justify-between text-xs ${innerSurface}`}>
              <div className="flex items-center gap-2">
                <WaveformIcon className="w-4 h-4 text-emerald-400 shrink-0" />
                <span>End-to-End Voice Latency</span>
              </div>
              <span className="font-mono font-semibold text-emerald-400">{m.audioLatencyMs} ms</span>
            </div>
          </div>

          <div className={`lg:col-span-7 p-4 sm:p-5 rounded-2xl border space-y-4 ${cardSurface}`}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Cpu className="w-4 h-4 text-indigo-400" />
                <h3 className="text-sm font-semibold">Jarvis Runtime & Connected Systems</h3>
              </div>
              <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-indigo-500/15 text-indigo-300">
                {onlineServicesCount} / {totalServicesCount} Services Online
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
              <div className={`p-3 rounded-xl border ${innerSurface}`}>
                <div className={`text-[10px] ${mutedText}`}>Jarvis Total RSS</div>
                <div className="text-sm font-mono font-semibold mt-1">{totalJarvisMb} MB</div>
              </div>
              <div className={`p-3 rounded-xl border ${innerSurface}`}>
                <div className={`text-[10px] ${mutedText}`}>Pi Agent Heap</div>
                <div className="text-sm font-mono font-semibold mt-1">{m.piHeapMb} MB</div>
              </div>
              <div className={`p-3 rounded-xl border ${innerSurface}`}>
                <div className={`text-[10px] ${mutedText}`}>Vector & Memory</div>
                <div className="text-sm font-mono font-semibold mt-1">{m.vectorIndexMb} MB</div>
              </div>
              <div className={`p-3 rounded-xl border ${innerSurface}`}>
                <div className={`text-[10px] ${mutedText}`}>Connected Systems</div>
                <div className="text-sm font-mono font-semibold text-zinc-300 mt-1">{connectedNodes.length} Active</div>
              </div>
            </div>

            <div className="space-y-2">
              <div className={`text-[11px] font-semibold uppercase tracking-wider ${mutedText}`}>
                Connected Systems ({connectedNodes.length})
              </div>
              {connectedNodes.length === 0 ? (
                <div className={`p-3.5 rounded-xl border text-xs text-center ${innerSurface} ${mutedText}`}>
                  0 connected systems reported.
                </div>
              ) : (
                connectedNodes.map((node) => (
                  <div key={node.id} className={`p-3 rounded-xl border flex items-center justify-between gap-3 ${innerSurface}`}>
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="w-2 h-2 rounded-full bg-emerald-400 shrink-0" />
                        <span className="text-xs font-mono font-semibold truncate">{node.name}</span>
                      </div>
                      <div className={`text-[11px] mt-0.5 truncate ${mutedText}`}>{node.role}</div>
                    </div>
                    <span className="text-[11px] font-mono text-zinc-400 shrink-0">{node.ip}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>

        <div className={`p-4 sm:p-5 rounded-2xl border space-y-3.5 ${cardSurface}`}>
          <div>
            <h3 className="text-sm font-semibold">Jarvis Local Servers & Daemons</h3>
            <p className={`text-xs mt-0.5 ${mutedText}`}>
              Active model: {selectedModel.name} · STT: {whisperModel} · TTS: {piperVoice}
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {services.map((srv) => {
              const isOnline = srv.status === 'online';
              return (
                <div key={srv.id} className={`p-3.5 rounded-xl border flex items-center justify-between gap-3 ${innerSurface}`}>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className={`w-2 h-2 rounded-full shrink-0 ${isOnline ? 'bg-emerald-400' : 'bg-rose-400'}`} />
                      <span className="text-xs font-semibold truncate">{srv.name}</span>
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-mono uppercase ${
                          isOnline ? 'bg-emerald-500/15 text-emerald-400' : 'bg-rose-500/15 text-rose-400'
                        }`}
                      >
                        {srv.status}
                      </span>
                    </div>
                    <div className={`text-[11px] font-mono mt-1 truncate ${mutedText}`}>
                      {srv.endpoint} · {srv.memoryMb} MB
                    </div>
                  </div>

                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => onRestartService(srv.id)}
                      title="Restart service"
                      className="p-1.5 rounded-lg bg-[#1d1d22] hover:bg-[#2a2a32] text-zinc-400 hover:text-white transition-colors"
                    >
                      <RefreshCw className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => onToggleService(srv.id)}
                      className={`px-2.5 py-1 rounded-lg text-[11px] font-medium transition-colors ${
                        isOnline ? 'bg-rose-500/15 text-rose-400 hover:bg-rose-500/25' : 'bg-emerald-500/15 text-emerald-400 hover:bg-emerald-500/25'
                      }`}
                    >
                      {isOnline ? 'Stop' : 'Start'}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
