import React, { useState } from 'react';
import {
  AlertCircle,
  Ban,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  GitBranch,
  Loader2
} from 'lucide-react';
import { LiveThoughtAccordion } from './LiveThoughtAccordion.jsx';
import { ToolCallCard } from './ToolCallCard.jsx';

/**
 * Kind UI Chain of Thought component adapted for ZYRAX.
 * Groups Reasoning and ToolCallCard items for one assistant turn.
 */
export function ChainOfThoughtGroup({ msg, darkMode = true }) {
  const [isOpen, setIsOpen] = useState(false);

  const hasThoughts = Array.isArray(msg?.thoughts) && msg.thoughts.length > 0;
  const hasTools = Array.isArray(msg?.toolCalls) && msg.toolCalls.length > 0;

  if (!hasThoughts && !hasTools) return null;

  const isRunning = Boolean(msg?.isStreaming);
  const isAborted = Boolean(msg?.aborted);
  const hasError =
    Boolean(msg?.hasError) ||
    (msg?.toolCalls || []).some((t) => t.status === 'error' || t.isError);

  const statusLabel = isRunning
    ? 'Working...'
    : isAborted
    ? 'Cancelled'
    : hasError
    ? 'Completed with errors'
    : 'Completed';

  const summaryParts = [];
  if (hasThoughts) summaryParts.push('Reasoning');
  if (hasTools) {
    summaryParts.push(`${msg.toolCalls.length} tool${msg.toolCalls.length === 1 ? '' : 's'}`);
  }

  const muted = darkMode ? 'text-zinc-400' : 'text-zinc-500';
  const border = darkMode ? 'border-[#242429]' : 'border-zinc-200';

  return (
    <div className={`w-full rounded-xl border ${border} ${darkMode ? 'bg-[#141417]' : 'bg-zinc-50/70'}`}>
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        className={`w-full px-3 py-2 flex items-center justify-between gap-2 text-left transition-colors rounded-xl ${
          darkMode ? 'hover:bg-[#1a1a1f]' : 'hover:bg-zinc-100'
        }`}
      >
        <div className="flex items-center gap-2 min-w-0">
          {isOpen ? (
            <ChevronDown className={`w-3.5 h-3.5 shrink-0 ${muted}`} />
          ) : (
            <ChevronRight className={`w-3.5 h-3.5 shrink-0 ${muted}`} />
          )}
          <GitBranch className="w-3.5 h-3.5 text-sky-400 shrink-0" />
          <span className="text-xs font-medium truncate">
            {summaryParts.join(' · ')}
          </span>
          <span className={`text-[11px] ${muted}`}>• {statusLabel}</span>
        </div>

        <div className="shrink-0">
          {isRunning ? (
            <Loader2 className="w-3.5 h-3.5 text-sky-400 animate-spin" />
          ) : isAborted ? (
            <Ban className="w-3.5 h-3.5 text-amber-400" />
          ) : hasError ? (
            <AlertCircle className="w-3.5 h-3.5 text-rose-400" />
          ) : (
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
          )}
        </div>
      </button>

      {isOpen && (
        <div className="px-3 pb-3 pt-1 space-y-2">
          {hasThoughts && (
            <LiveThoughtAccordion
              thoughts={msg.thoughts}
              duration={msg.thoughtDuration}
              isStreaming={Boolean(msg.isStreaming && !msg.content)}
              darkMode={darkMode}
            />
          )}
          {hasTools &&
            msg.toolCalls.map((tc) => (
              <ToolCallCard key={tc.id} tool={tc} darkMode={darkMode} />
            ))}
        </div>
      )}
    </div>
  );
}
