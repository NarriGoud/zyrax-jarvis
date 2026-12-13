import React, { useState, useEffect } from 'react';
import { CheckCircle2, ChevronRight, Loader2 } from 'lucide-react';
import { highlightSearchText } from './FormattedMessage.jsx';

export function LiveThoughtAccordion({
  thoughts = [],
  duration = '4 s',
  isStreaming = false,
  defaultOpen = false,
  darkMode = true,
  searchQuery = '',
  isFocusedMatch = false
}) {
  const [open, setOpen] = useState(defaultOpen || isStreaming);

  useEffect(() => {
    if (isStreaming) setOpen(true);
  }, [isStreaming]);

  useEffect(() => {
    if (defaultOpen) setOpen(true);
  }, [defaultOpen]);

  useEffect(() => {
    if (searchQuery && thoughts.some((t) => t.toLowerCase().includes(searchQuery.toLowerCase()))) {
      setOpen(true);
    }
  }, [searchQuery, thoughts]);

  if (!thoughts || thoughts.length === 0) return null;

  return (
    <div className="mb-3">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className={`inline-flex items-center gap-2 text-xs font-medium py-1 px-2 rounded-lg transition-colors ${
          darkMode ? 'text-zinc-400 hover:text-zinc-200 hover:bg-[#222226]' : 'text-zinc-500 hover:text-zinc-800 hover:bg-zinc-100'
        }`}
      >
        {isStreaming ? (
          <Loader2 className="w-3.5 h-3.5 text-[#5b9cf6] animate-spin" />
        ) : (
          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
        )}
        <span>{isStreaming ? 'Thinking...' : `Thought for ${duration}`}</span>
        <ChevronRight className={`w-3.5 h-3.5 transition-transform duration-150 ${open ? 'rotate-90' : ''}`} />
      </button>

      {open && (
        <div className={`mt-2 pl-3 ml-2 border-l space-y-1.5 text-xs leading-relaxed ${darkMode ? 'border-[#2c2c32] text-zinc-400' : 'border-zinc-200 text-zinc-600'}`}>
          {thoughts.map((step, i) => (
            <div key={i} className="flex items-start gap-2">
              <span className={`w-1.5 h-1.5 rounded-full mt-1.5 shrink-0 ${isStreaming && i === thoughts.length - 1 ? 'bg-[#5b9cf6] animate-pulse' : 'bg-zinc-500'}`} />
              <span>{highlightSearchText(step, searchQuery, isFocusedMatch)}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
