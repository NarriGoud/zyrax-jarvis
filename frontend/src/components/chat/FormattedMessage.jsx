import React, { useState } from 'react';
import { Check, Copy } from 'lucide-react';

export function highlightSearchText(text, query, isFocused = false) {
  if (!text || typeof text !== 'string') return text;
  const trimmed = (query || '').trim();
  if (!trimmed) return text;

  const escaped = trimmed.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const regex = new RegExp(`(${escaped})`, 'gi');
  const parts = text.split(regex);
  if (parts.length === 1) return text;

  return parts.map((part, idx) =>
    part.toLowerCase() === trimmed.toLowerCase() ? (
      <mark
        key={idx}
        className={`px-1 py-0.2 rounded font-semibold ${
          isFocused ? 'bg-amber-400 text-zinc-950 ring-2 ring-amber-300' : 'bg-amber-400/80 text-zinc-950'
        }`}
      >
        {part}
      </mark>
    ) : (
      <React.Fragment key={idx}>{part}</React.Fragment>
    )
  );
}

function renderInlineFormatting(text, darkMode, searchQuery, isFocusedMatch) {
  if (!text) return null;
  const tokens = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return tokens.map((tok, i) => {
    if (tok.startsWith('**') && tok.endsWith('**')) {
      return (
        <strong key={i} className={darkMode ? 'font-semibold text-white' : 'font-semibold text-zinc-950'}>
          {highlightSearchText(tok.slice(2, -2), searchQuery, isFocusedMatch)}
        </strong>
      );
    }
    if (tok.startsWith('`') && tok.endsWith('`')) {
      return (
        <code
          key={i}
          className={`px-1.5 py-0.5 mx-0.5 rounded-md font-mono text-[12px] ${
            darkMode
              ? 'bg-[#252529] text-[#93c5fd] border border-[#323238]'
              : 'bg-zinc-100 text-indigo-700 border border-zinc-200'
          }`}
        >
          {highlightSearchText(tok.slice(1, -1), searchQuery, isFocusedMatch)}
        </code>
      );
    }
    return <React.Fragment key={i}>{highlightSearchText(tok, searchQuery, isFocusedMatch)}</React.Fragment>;
  });
}

export function CodeBlockWithCopy({ language, code, darkMode, searchQuery, isFocusedMatch }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator?.clipboard?.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className={`my-3 rounded-xl border overflow-hidden ${darkMode ? 'bg-[#111113] border-[#28282e]' : 'bg-zinc-950 border-zinc-800'}`}>
      <div className="px-3.5 py-2 bg-[#18181c] border-b border-[#26262c] flex items-center justify-between text-[11px] text-zinc-400 font-mono">
        <span className="uppercase">{language || 'CODE'}</span>
        <button type="button" onClick={handleCopy} className="inline-flex items-center gap-1.5 text-zinc-400 hover:text-white transition-colors">
          {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
          <span>{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </div>
      <pre className="p-3.5 text-xs font-mono text-zinc-200 overflow-x-auto leading-relaxed">
        <code>{highlightSearchText(code, searchQuery, isFocusedMatch)}</code>
      </pre>
    </div>
  );
}

export function FormattedMessage({ content, darkMode, searchQuery = '', isFocusedMatch = false }) {
  if (!content) return null;
  const segments = content.split(/(```[\s\S]*?```)/g);

  return (
    <div className="space-y-2.5 text-[13px] sm:text-[14px] leading-relaxed">
      {segments.map((segment, segIdx) => {
        if (segment.startsWith('```') && segment.endsWith('```')) {
          const lines = segment.slice(3, -3).split('\n');
          return (
            <CodeBlockWithCopy
              key={segIdx}
              language={lines[0]?.trim() || ''}
              code={lines.slice(1).join('\n')}
              darkMode={darkMode}
              searchQuery={searchQuery}
              isFocusedMatch={isFocusedMatch}
            />
          );
        }

        const blocks = segment.split('\n\n').filter((b) => b.trim() !== '');
        return blocks.map((block, bIdx) => {
          const trimmed = block.trim();
          if (trimmed.startsWith('### ')) {
            return (
              <h4 key={`${segIdx}-${bIdx}`} className={`text-sm font-semibold pt-1 ${darkMode ? 'text-white' : 'text-zinc-900'}`}>
                {highlightSearchText(trimmed.slice(4), searchQuery, isFocusedMatch)}
              </h4>
            );
          }

          const lines = trimmed.split('\n');
          if (lines.every((l) => l.trim().startsWith('- '))) {
            return (
              <ul key={`${segIdx}-${bIdx}`} className="space-y-1.5 pl-1">
                {lines.map((line, lIdx) => (
                  <li key={lIdx} className="flex items-start gap-2">
                    <span className="w-1.5 h-1.5 rounded-full bg-[#5b9cf6] mt-2 shrink-0" />
                    <span className="flex-1">{renderInlineFormatting(line.trim().slice(2), darkMode, searchQuery, isFocusedMatch)}</span>
                  </li>
                ))}
              </ul>
            );
          }

          return (
            <p key={`${segIdx}-${bIdx}`} className="whitespace-pre-wrap">
              {renderInlineFormatting(trimmed, darkMode, searchQuery, isFocusedMatch)}
            </p>
          );
        });
      })}
    </div>
  );
}
