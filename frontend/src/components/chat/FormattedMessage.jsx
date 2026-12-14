import React, { useState } from 'react';
import { Check, Copy, WrapText } from 'lucide-react';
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

function repairStreamingMarkdown(raw) {
  const fenceMatches = raw.match(/```/g);
  if (fenceMatches && fenceMatches.length % 2 === 1) {
    return `${raw}\n\`\`\``;
  }
  return raw;
}

function splitMarkdownBlocks(raw) {
  const blocks = [];
  const regex = /```([^\n`]*)\n([\s\S]*?)```/g;
  let lastIndex = 0;
  let match;
  while ((match = regex.exec(raw)) !== null) {
    if (match.index > lastIndex) {
      blocks.push({ type: 'prose', content: raw.slice(lastIndex, match.index) });
    }
    blocks.push({
      type: 'code',
      language: (match[1] || '').trim() || 'text',
      code: match[2].replace(/\n$/, '')
    });
    lastIndex = regex.lastIndex;
  }
  if (lastIndex < raw.length) {
    blocks.push({ type: 'prose', content: raw.slice(lastIndex) });
  }
  return blocks;
}

function CodeBlock({ code, language, darkMode }) {
  const [copied, setCopied] = useState(false);
  const [wrap, setWrap] = useState(false);

  const handleCopy = () => {
    navigator.clipboard?.writeText(code).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  };

  return (
    <div
      className={`my-3.5 rounded-xl border overflow-hidden ${
        darkMode ? 'bg-[#121214] border-[#28282e]' : 'bg-zinc-50 border-zinc-200'
      }`}
    >
      <div
        className={`px-3 py-1.5 border-b flex items-center justify-between text-[11px] ${
          darkMode ? 'bg-[#18181c] border-[#26262c] text-zinc-400' : 'bg-zinc-100 border-zinc-200 text-zinc-600'
        }`}
      >
        <span className="font-mono font-medium">{language}</span>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setWrap((w) => !w)}
            className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded transition-colors ${
              wrap
                ? 'bg-sky-500/20 text-sky-400'
                : darkMode
                ? 'hover:bg-[#24242a] hover:text-zinc-200'
                : 'hover:bg-zinc-200 hover:text-zinc-900'
            }`}
            title="Toggle line wrap"
          >
            <WrapText className="w-3 h-3" />
            <span>{wrap ? 'Wrapped' : 'Wrap'}</span>
          </button>
          <button
            type="button"
            onClick={handleCopy}
            className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded transition-colors ${
              darkMode ? 'hover:bg-[#24242a] hover:text-zinc-200' : 'hover:bg-zinc-200 hover:text-zinc-900'
            }`}
            title="Copy code"
          >
            {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
            <span>{copied ? 'Copied' : 'Copy'}</span>
          </button>
        </div>
      </div>
      <pre
        className={`p-3 text-xs font-mono overflow-x-auto ${
          wrap ? 'whitespace-pre-wrap break-words' : 'whitespace-pre'
        } ${darkMode ? 'text-zinc-200' : 'text-zinc-800'}`}
      >
        <code>{code}</code>
      </pre>
    </div>
  );
}

export function FormattedMessage({ content, text, streaming = false, darkMode = true }) {
  const raw = content ?? text;
  if (!raw) return null;

  const prepared = streaming ? repairStreamingMarkdown(raw) : raw;
  const blocks = splitMarkdownBlocks(prepared);

  return (
    <div
      className={`text-[13.5px] leading-relaxed space-y-3 [&_p]:my-2.5 [&_p:first-child]:mt-0 [&_p:last-child]:mb-0 [&_ul]:list-disc [&_ul]:pl-5 [&_ul]:my-2.5 [&_ol]:list-decimal [&_ol]:pl-5 [&_ol]:my-2.5 [&_li]:my-1 [&_li>ul]:my-1 [&_li>ol]:my-1 [&_code]:px-1.5 [&_code]:py-0.5 [&_code]:rounded [&_code]:font-mono [&_code]:text-[12px] [&_h1]:text-base [&_h1]:font-semibold [&_h1]:mt-4 [&_h1]:mb-2 [&_h2]:text-sm [&_h2]:font-semibold [&_h2]:mt-3.5 [&_h2]:mb-1.5 [&_h3]:text-sm [&_h3]:font-semibold [&_h3]:mt-3 [&_h3]:mb-1 [&_a]:text-sky-400 [&_a]:underline [&_table]:w-full [&_table]:border-collapse [&_table]:my-3.5 [&_th]:border [&_th]:px-2.5 [&_th]:py-1.5 [&_td]:border [&_td]:px-2.5 [&_td]:py-1.5 [&_blockquote]:border-l-2 [&_blockquote]:pl-3.5 [&_blockquote]:my-3 [&_blockquote]:italic [&_hr]:my-4 [&_hr]:border-t ${
        darkMode
          ? 'text-zinc-200 [&_strong]:text-white [&_code]:bg-[#26262c] [&_code]:text-sky-300 [&_th]:border-[#2e2e36] [&_td]:border-[#2e2e36] [&_blockquote]:border-zinc-600 [&_blockquote]:text-zinc-400 [&_hr]:border-[#2a2a30]'
          : 'text-zinc-800 [&_strong]:text-zinc-950 [&_code]:bg-zinc-200/80 [&_code]:text-sky-700 [&_th]:border-zinc-300 [&_td]:border-zinc-300 [&_blockquote]:border-zinc-300 [&_blockquote]:text-zinc-600 [&_hr]:border-zinc-200'
      }`}
    >
      {blocks.map((blk, idx) =>
        blk.type === 'code' ? (
          <CodeBlock key={idx} code={blk.code} language={blk.language} darkMode={darkMode} />
        ) : (
          <div
            key={idx}
            dangerouslySetInnerHTML={{ __html: marked.parse(blk.content, { breaks: true, gfm: true }) }}
          />
        )
      )}
    </div>
  );
}
