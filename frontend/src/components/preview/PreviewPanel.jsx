import React, { useState } from 'react';
import { Eye, Globe, Lock, MonitorPlay, RefreshCw, Terminal as TerminalIcon, X } from 'lucide-react';

export function PreviewPanel({
  isOpen,
  onClose,
  rightPanelTab,
  setRightPanelTab,
  browserDisplayMode: controlledDisplayMode,
  setBrowserDisplayMode: setControlledDisplayMode,
  rightPanelWidth,
  onStartResize,
  browserUrl,
  setBrowserUrl,
  browserInput,
  setBrowserInput,
  playwrightStreamFrame = null,
  terminalLogs,
  terminalCmd,
  setTerminalCmd,
  onTerminalSubmit,
  darkMode
}) {
  const [localDisplayMode, setLocalDisplayMode] = useState('iframe'); // 'iframe' | 'playwright'
  const browserDisplayMode = controlledDisplayMode ?? localDisplayMode;
  const setBrowserDisplayMode = setControlledDisplayMode ?? setLocalDisplayMode;
  const [reloadNonce, setReloadNonce] = useState(0);

  if (!isOpen) return null;

  const normalizedUrl =
    browserUrl && !/^https?:\/\//i.test(browserUrl) ? `http://${browserUrl}` : browserUrl;

  return (
    <>
      <div onClick={onClose} className="fixed inset-0 z-30 bg-black/60 backdrop-blur-xs lg:hidden" />

      <div
        onMouseDown={onStartResize}
        className="hidden lg:block w-1 cursor-col-resize bg-[#232328] hover:bg-[#5b9cf6] transition-colors"
      />

      <aside
        style={{ width: typeof window !== 'undefined' && window.innerWidth >= 1024 ? rightPanelWidth : undefined }}
        className={`fixed lg:static inset-y-0 right-0 z-40 w-full max-w-md lg:max-w-none flex flex-col border-l ${
          darkMode ? 'bg-[#141416] border-[#232328]' : 'bg-white border-zinc-200'
        }`}
      >
        <div className="h-14 px-3.5 border-b border-[#232328] flex items-center justify-between gap-2 shrink-0">
          <div className="inline-flex p-1 rounded-xl bg-[#1c1c20] border border-[#2a2a30] text-xs font-medium">
            <button
              type="button"
              onClick={() => setRightPanelTab('browser')}
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-lg transition-colors ${
                rightPanelTab === 'browser' ? 'bg-[#2a2a30] text-white' : 'text-zinc-400'
              }`}
            >
              <Globe className="w-3.5 h-3.5" />
              <span>Browser</span>
            </button>
            <button
              type="button"
              onClick={() => setRightPanelTab('terminal')}
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-lg transition-colors ${
                rightPanelTab === 'terminal' ? 'bg-[#2a2a30] text-white' : 'text-zinc-400'
              }`}
            >
              <TerminalIcon className="w-3.5 h-3.5" />
              <span>Terminal</span>
            </button>
          </div>

          <div className="flex items-center gap-1.5">
            {rightPanelTab === 'browser' && (
              <div className="inline-flex p-0.5 rounded-lg bg-[#1c1c20] border border-[#2a2a30] text-[11px]">
                <button
                  type="button"
                  onClick={() => setBrowserDisplayMode('iframe')}
                  className={`px-2 py-1 rounded-md transition-colors ${
                    browserDisplayMode === 'iframe' ? 'bg-[#2a2a30] text-sky-300 font-medium' : 'text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  Live Page
                </button>
                <button
                  type="button"
                  onClick={() => setBrowserDisplayMode('playwright')}
                  className={`px-2 py-1 rounded-md transition-colors ${
                    browserDisplayMode === 'playwright' ? 'bg-[#2a2a30] text-emerald-300 font-medium' : 'text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  Playwright Stream
                </button>
              </div>
            )}

            <button
              type="button"
              onClick={onClose}
              className="lg:hidden p-1.5 rounded-lg text-zinc-400 hover:text-white hover:bg-[#222227]"
              title="Close preview"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {rightPanelTab === 'browser' ? (
          <div className="flex-1 flex flex-col min-h-0">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                setBrowserUrl(browserInput);
                setReloadNonce((n) => n + 1);
              }}
              className="p-2.5 border-b border-[#232328] flex items-center gap-2 bg-[#161619]"
            >
              <Lock className="w-3.5 h-3.5 text-emerald-400 shrink-0 ml-1" />
              <input
                type="text"
                value={browserInput}
                onChange={(e) => setBrowserInput(e.target.value)}
                placeholder="http://localhost:3000"
                className="flex-1 bg-[#101012] border border-[#28282e] rounded-lg px-2.5 py-1 text-xs font-mono text-zinc-200 outline-none min-w-0"
              />
              <button
                type="button"
                onClick={() => setReloadNonce((n) => n + 1)}
                className="p-1.5 rounded-lg bg-[#222227] hover:bg-[#2c2c33] text-zinc-300"
                title="Reload viewport"
              >
                <RefreshCw className="w-3.5 h-3.5" />
              </button>
            </form>

            {browserDisplayMode === 'iframe' ? (
              <div className="flex-1 relative bg-white min-h-0">
                <iframe
                  key={`${normalizedUrl}-${reloadNonce}`}
                  src={normalizedUrl}
                  title="Jarvis Live Browser Viewport"
                  className="w-full h-full border-0 bg-white"
                  sandbox="allow-same-origin allow-scripts allow-forms allow-popups allow-modals"
                />
              </div>
            ) : (
              <div className="flex-1 flex flex-col items-center justify-center bg-[#0d0d0f] p-4 min-h-0 overflow-hidden">
                {playwrightStreamFrame ? (
                  <img
                    src={playwrightStreamFrame}
                    alt="Playwright MCP Live Stream"
                    className="w-full h-full object-contain rounded-lg border border-[#26262c]"
                  />
                ) : (
                  <div className="max-w-xs text-center space-y-2.5">
                    <div className="w-11 h-11 rounded-2xl bg-[#18181c] border border-[#28282e] flex items-center justify-center mx-auto text-emerald-400">
                      <MonitorPlay className="w-5 h-5" />
                    </div>
                    <div className="text-xs font-semibold text-zinc-200">
                      Playwright MCP Viewport Ready
                    </div>
                    <p className="text-[11px] text-zinc-500 leading-relaxed">
                      Waiting for live browser frames from Playwright MCP stream, or switch to{' '}
                      <button
                        type="button"
                        onClick={() => setBrowserDisplayMode('iframe')}
                        className="text-sky-400 hover:underline font-medium"
                      >
                        Live Page
                      </button>{' '}
                      to render <span className="font-mono text-zinc-400">{normalizedUrl}</span> directly.
                    </p>
                  </div>
                )}
              </div>
            )}
          </div>
        ) : (
          <div className="flex-1 flex flex-col min-h-0 bg-[#0e0e10] font-mono text-xs">
            <div className="flex-1 overflow-y-auto p-3.5 space-y-1.5">
              {terminalLogs.map((log, i) => (
                <div
                  key={i}
                  className={
                    log.type === 'command'
                      ? 'text-white font-semibold pt-1'
                      : log.type === 'success'
                      ? 'text-emerald-400'
                      : log.type === 'system'
                      ? 'text-sky-400'
                      : 'text-zinc-400'
                  }
                >
                  {log.text}
                </div>
              ))}
            </div>
            <form onSubmit={onTerminalSubmit} className="p-2.5 border-t border-[#232328] flex items-center gap-2 bg-[#141416]">
              <span className="text-emerald-400 font-bold">$</span>
              <input
                type="text"
                value={terminalCmd}
                onChange={(e) => setTerminalCmd(e.target.value)}
                placeholder="Type help, status, ls, pwd, or clear..."
                className="flex-1 bg-transparent text-zinc-200 outline-none"
              />
            </form>
          </div>
        )}
      </aside>
    </>
  );
}
