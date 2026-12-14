import React, { useState } from 'react';
import {
  AlertCircle,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Copy,
  Loader2,
  Wrench
} from 'lucide-react';
import { marked } from 'marked';

/**
 * Map a ZYRAX SSE tool_call object into Kind UI's `call` data model.
 */
export function toKindToolCall(tool) {
  const status = tool?.status || 'running';
  let state = 'input-available';
  if (status === 'error' || tool?.isError) state = 'output-error';
  else if (status === 'completed') state = 'output-available';
  else if (status === 'running') state = tool?.result !== undefined ? 'output-preliminary' : 'running';

  const durationSeconds =
    tool?.startedAt && tool?.endedAt
      ? Math.max(0.1, (tool.endedAt - tool.startedAt) / 1000).toFixed(1)
      : null;

  return {
    toolCallId: tool?.id || 'tool-call',
    toolName: tool?.name || tool?.title || 'tool',
    state,
    input: tool?.args,
    output: tool?.isError ? undefined : tool?.result,
    errorText: tool?.isError
      ? typeof tool?.result === 'string'
        ? tool.result
        : JSON.stringify(tool?.result ?? 'Tool execution failed')
      : undefined,
    durationSeconds
  };
}

function CopyButton({ text, darkMode }) {
  const [copied, setCopied] = useState(false);
  if (!text) return null;
  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        navigator.clipboard?.writeText(text).then(() => {
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        });
      }}
      className={`p-1 rounded-md transition-colors ${
        darkMode ? 'text-zinc-400 hover:text-white hover:bg-[#26262c]' : 'text-zinc-500 hover:text-zinc-900 hover:bg-zinc-200'
      }`}
      title="Copy"
    >
      {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
    </button>
  );
}

export function ToolCallCard({ tool, darkMode = true }) {
  const [isOpen, setIsOpen] = useState(false);
  const call = toKindToolCall(tool);

  const isRunning = call.state === 'running' || call.state === 'input-available' || call.state === 'output-preliminary';
  const isError = call.state === 'output-error';

  const inputText =
    call.input !== undefined && call.input !== null
      ? typeof call.input === 'string'
        ? call.input
        : JSON.stringify(call.input, null, 2)
      : '';

  const hasOutput = call.output !== undefined && call.output !== null && call.output !== '';
  const outputText = hasOutput
    ? typeof call.output === 'string'
      ? call.output
      : JSON.stringify(call.output, null, 2)
    : '';

  const surface = darkMode ? 'bg-[#121214] border-[#26262c]' : 'bg-zinc-50 border-zinc-200';
  const innerSurface = darkMode ? 'bg-[#18181c] border-[#2a2a30]' : 'bg-white border-zinc-200';
  const muted = darkMode ? 'text-zinc-400' : 'text-zinc-500';

  return (
    <div className={`w-full rounded-xl border overflow-hidden ${surface}`}>
      {/* ToolTrigger */}
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        className={`w-full px-3 py-2 flex items-center justify-between gap-2.5 text-left transition-colors ${
          darkMode ? 'hover:bg-[#18181c]' : 'hover:bg-zinc-100'
        }`}
      >
        <div className="flex items-center gap-2 min-w-0">
          {isOpen ? (
            <ChevronDown className={`w-3.5 h-3.5 shrink-0 ${muted}`} />
          ) : (
            <ChevronRight className={`w-3.5 h-3.5 shrink-0 ${muted}`} />
          )}
          <Wrench className={`w-3.5 h-3.5 shrink-0 ${isError ? 'text-rose-400' : 'text-sky-400'}`} />
          <span className="text-xs font-mono font-semibold truncate">{call.toolName}</span>
          {call.state === 'output-preliminary' && (
            <span className="px-1.5 py-0.5 rounded text-[10px] bg-amber-500/15 text-amber-400">
              Preliminary
            </span>
          )}
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {call.durationSeconds && (
            <span className={`text-[11px] font-mono ${muted}`}>{call.durationSeconds}s</span>
          )}
          {isRunning ? (
            <Loader2 className="w-3.5 h-3.5 text-sky-400 animate-spin" />
          ) : isError ? (
            <AlertCircle className="w-3.5 h-3.5 text-rose-400" />
          ) : (
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
          )}
        </div>
      </button>

      {/* ToolContent */}
      {isOpen && (
        <div className={`px-3 pb-3 pt-1 space-y-2.5 border-t ${darkMode ? 'border-[#222227]' : 'border-zinc-200'}`}>
          {inputText && (
            <div className={`rounded-lg border p-2.5 ${innerSurface}`}>
              <div className="flex items-center justify-between mb-1">
                <span className={`text-[10px] font-semibold uppercase tracking-wider ${muted}`}>Input</span>
                <CopyButton text={inputText} darkMode={darkMode} />
              </div>
              <pre className="text-[11px] font-mono overflow-x-auto whitespace-pre-wrap break-all text-zinc-300">
                {inputText}
              </pre>
            </div>
          )}

          {hasOutput && (
            <div className={`rounded-lg border p-2.5 ${innerSurface}`}>
              <div className="flex items-center justify-between mb-1">
                <span className={`text-[10px] font-semibold uppercase tracking-wider ${muted}`}>
                  Output {call.state === 'output-preliminary' ? '(Preliminary)' : ''}
                </span>
                <CopyButton text={outputText} darkMode={darkMode} />
              </div>
              <div className="max-h-[240px] overflow-y-auto pr-1">
                {typeof call.output === 'string' ? (
                  <div
                    className="text-xs leading-relaxed text-zinc-200 break-words [&_pre]:overflow-x-auto [&_pre]:whitespace-pre-wrap [&_pre]:break-words [&_code]:font-mono"
                    dangerouslySetInnerHTML={{ __html: marked.parse(call.output, { breaks: true, gfm: true }) }}
                  />
                ) : (
                  <pre className="text-[11px] font-mono overflow-x-auto whitespace-pre-wrap break-all text-zinc-300">
                    {outputText}
                  </pre>
                )}
              </div>
            </div>
          )}

          {isError && call.errorText && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-2.5 text-xs text-rose-300 font-mono whitespace-pre-wrap break-all">
              {call.errorText}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
