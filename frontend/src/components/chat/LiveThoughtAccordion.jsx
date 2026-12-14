import React, { useState, useEffect } from 'react';
import { Brain, ChevronDown, ChevronRight, Loader2 } from 'lucide-react';
import { marked } from 'marked';

/**
 * Kind UI Reasoning component adapted for ZYRAX.
 * Renders streamed `thinking_delta` content with `autoOpen="running"`
 * and independent expand/collapse state.
 */
export function LiveThoughtAccordion({
  thoughts = [],
  duration = '',
  isStreaming = false,
  darkMode = true
}) {
  const [isOpen, setIsOpen] = useState(isStreaming);

  useEffect(() => {
    if (isStreaming) {
      setIsOpen(true);
    }
  }, [isStreaming]);

  if (!thoughts || thoughts.length === 0) return null;

  const fullText = thoughts.join('\n\n');
  const titleText = isStreaming
    ? 'Thinking...'
    : duration
    ? `Thought for ${duration}`
    : 'Thought process';

  const surface = darkMode ? 'bg-[#121214] border-[#26262c]' : 'bg-zinc-50 border-zinc-200';
  const muted = darkMode ? 'text-zinc-400' : 'text-zinc-500';

  return (
    <div className={`w-full rounded-xl border overflow-hidden ${surface}`}>
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        className={`w-full px-3 py-2 flex items-center justify-between gap-2 text-left transition-colors ${
          darkMode ? 'hover:bg-[#18181c]' : 'hover:bg-zinc-100'
        }`}
      >
        <div className="flex items-center gap-2 min-w-0">
          {isOpen ? (
            <ChevronDown className={`w-3.5 h-3.5 shrink-0 ${muted}`} />
          ) : (
            <ChevronRight className={`w-3.5 h-3.5 shrink-0 ${muted}`} />
          )}
          <Brain className="w-3.5 h-3.5 text-purple-400 shrink-0" />
          <span className="text-xs font-medium truncate">{titleText}</span>
        </div>
        {isStreaming && <Loader2 className="w-3.5 h-3.5 text-purple-400 animate-spin shrink-0" />}
      </button>

      {isOpen && (
        <div
          className={`px-3 pb-3 pt-2 border-t text-xs leading-relaxed [&_pre]:overflow-x-auto [&_code]:font-mono ${
            darkMode
              ? 'border-[#222227] text-zinc-300'
              : 'border-zinc-200 text-zinc-700'
          }`}
          dangerouslySetInnerHTML={{ __html: marked.parse(fullText, { breaks: true, gfm: true }) }}
        />
      )}
    </div>
  );
}
