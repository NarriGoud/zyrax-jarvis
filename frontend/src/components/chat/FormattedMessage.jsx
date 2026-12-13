import React from 'react';
import { marked } from 'marked';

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

export function FormattedMessage({ content, text, darkMode = true }) {
  const raw = content ?? text;
  if (!raw) return null;
  const html = marked.parse(raw, { breaks: true, gfm: true });
  return (
    <div
      className={`text-[13.5px] leading-relaxed space-y-2 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5 [&_li]:my-0.5 [&_code]:px-1.5 [&_code]:py-0.5 [&_code]:rounded [&_code]:font-mono [&_code]:text-[12px] [&_pre]:p-3 [&_pre]:rounded-xl [&_pre]:overflow-x-auto [&_h1]:text-base [&_h1]:font-semibold [&_h2]:text-sm [&_h2]:font-semibold [&_h3]:text-sm [&_h3]:font-semibold [&_a]:text-sky-400 [&_a]:underline ${
        darkMode
          ? 'text-zinc-200 [&_strong]:text-white [&_code]:bg-[#26262c] [&_code]:text-sky-300 [&_pre]:bg-[#141416] [&_pre]:border [&_pre]:border-[#28282e]'
          : 'text-zinc-800 [&_strong]:text-zinc-950 [&_code]:bg-zinc-200/80 [&_code]:text-sky-700 [&_pre]:bg-zinc-100 [&_pre]:border [&_pre]:border-zinc-200'
      }`}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}
