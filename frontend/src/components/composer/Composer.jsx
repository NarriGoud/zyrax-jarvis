import React, { useState, useEffect, useRef, createContext, useContext } from 'react';
import {
  ArrowUp,
  AtSign,
  Bot,
  Check,
  ChevronDown,
  Command,
  FileCode,
  FileText,
  Link2,
  Mic,
  Plus,
  Shield,
  Sparkles,
  Square,
  X
} from 'lucide-react';
import { APPROVAL_OPTIONS, EFFORT_OPTIONS, MODEL_OPTIONS } from '../../constants/index.js';
import { SettingsToggle } from '../shared/SettingsToggle.jsx';

const ComposerContext = createContext(null);

const MAX_FILE_BYTES = 10 * 1024 * 1024;
const MAX_TOTAL_BYTES = 25 * 1024 * 1024;
const _IMAGE_EXTS = new Set(['.png', '.jpg', '.jpeg', '.webp']);
const _SUPPORTED_EXTS = new Set([
  '.png', '.jpg', '.jpeg', '.webp', '.pdf',
  '.txt', '.md', '.markdown', '.py', '.js', '.jsx', '.ts', '.tsx',
  '.json', '.yaml', '.yml', '.toml', '.ini', '.cfg', '.csv', '.xml',
  '.css', '.html', '.sql', '.sh', '.bat', '.ps1', '.c', '.cpp', '.h',
  '.hpp', '.java', '.go', '.rs', '.php'
]);
const _ACCEPT_ATTR = Array.from(_SUPPORTED_EXTS).join(',');

function formatBytes(bytes) {
  if (!bytes || bytes < 1024) return `${bytes || 0} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function Composer({
  children,
  mentions = [],
  commands = [],
  initialAttachments = [],
  model,
  setModel,
  effort,
  setEffort,
  webSearch,
  setWebSearch,
  memoryEnabled,
  setMemoryEnabled,
  approvalMode,
  setApprovalMode,
  onSubmit,
  onStop,
  darkMode = true,
  sendWithEnter = true,
  availableModels = MODEL_OPTIONS,
  agents = [],
  selectedAgentId = '',
  onSelectAgent,
  prompt: controlledPrompt,
  setPrompt: setControlledPrompt,
  'aria-label': ariaLabel = 'Message'
}) {
  const [internalPrompt, setInternalPrompt] = useState('');
  const prompt = controlledPrompt !== undefined ? controlledPrompt : internalPrompt;
  const setPrompt = setControlledPrompt || setInternalPrompt;
  const [attachments, setAttachments] = useState(initialAttachments);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [triggerType, setTriggerType] = useState(null);
  const [triggerQuery, setTriggerQuery] = useState('');
  const [selectedTriggerIndex, setSelectedTriggerIndex] = useState(0);
  const [isDraggingOver, setIsDraggingOver] = useState(false);
  const textareaRef = useRef(null);

  const filteredTriggers = React.useMemo(() => {
    if (!triggerType) return [];
    const list = triggerType === '@' ? mentions : commands;
    const q = triggerQuery.toLowerCase();
    return list.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.value.toLowerCase().includes(q) ||
        item.description.toLowerCase().includes(q)
    );
  }, [triggerType, triggerQuery, mentions, commands]);

  const handlePromptChange = (val) => {
    setPrompt(val);
    const match = val.match(/(?:^|\s)([@/])([^\s@/]*)$/);
    if (match) {
      setTriggerType(match[1]);
      setTriggerQuery(match[2]);
      setSelectedTriggerIndex(0);
    } else {
      setTriggerType(null);
      setTriggerQuery('');
    }
  };

  const applyTriggerItem = (item) => {
    if (!item) return;
    if (triggerType === '@') {
      const cleaned = prompt.replace(/(?:^|\s)@([^\s@/]*)$/, ' ').trimStart();
      setPrompt(cleaned);
      setAttachments((prev) =>
        prev.some((a) => a.label === item.value)
          ? prev
          : [...prev, { id: `att-${Date.now()}`, label: item.value, kind: 'file' }]
      );
    } else if (triggerType === '/') {
      const replaced = prompt.replace(/(?:^|\s)\/([^\s@/]*)$/, `/${item.value} `).trimStart();
      setPrompt(replaced);
    }
    setTriggerType(null);
    setTriggerQuery('');
    textareaRef.current?.focus();
  };

  const addAttachment = (label, kind = 'file') => {
    setAttachments((prev) =>
      prev.some((a) => a.label === label)
        ? prev
        : [...prev, { id: `att-${Date.now()}-${Math.random()}`, label, kind }]
    );
  };

  const [attachmentError, setAttachmentError] = useState(null);

  useEffect(() => {
    return () => {
      attachments.forEach((a) => {
        if (a.previewUrl) URL.revokeObjectURL(a.previewUrl);
      });
    };
  }, []);

  const addFiles = (fileList) => {
    const incoming = Array.from(fileList || []);
    if (incoming.length === 0) return;
    setAttachmentError(null);
    setAttachments((prev) => {
      let next = [...prev];
      let totalBytes = next.reduce((acc, a) => acc + (a.size || 0), 0);
      for (const f of incoming) {
        const dotIdx = f.name.lastIndexOf('.');
        const ext = dotIdx >= 0 ? f.name.slice(dotIdx).toLowerCase() : '';
        if (!ext || !_SUPPORTED_EXTS.has(ext)) {
          setAttachmentError(`Unsupported file type: ${f.name}`);
          continue;
        }
        if (f.size === 0 || f.size > MAX_FILE_BYTES) {
          setAttachmentError(`File "${f.name}" must be between 1 B and 10 MB`);
          continue;
        }
        if (totalBytes + f.size > MAX_TOTAL_BYTES) {
          setAttachmentError('Total attachments cannot exceed 25 MB');
          continue;
        }
        const isDup = next.some(
          (a) => a.file && a.name === f.name && a.size === f.size && a.file.lastModified === f.lastModified
        );
        if (isDup) continue;

        const kind = _IMAGE_EXTS.has(ext) ? 'image' : ext === '.pdf' ? 'pdf' : 'text';
        const previewUrl = kind === 'image' ? URL.createObjectURL(f) : null;
        totalBytes += f.size;
        next.push({
          id: `att-local-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
          file: f,
          label: f.name,
          name: f.name,
          mimeType: f.type || '',
          size: f.size,
          kind,
          previewUrl
        });
      }
      return next;
    });
  };

  const removeAttachment = (id) => {
    setAttachmentError(null);
    setAttachments((prev) => {
      const target = prev.find((a) => a.id === id);
      if (target?.previewUrl) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((a) => a.id !== id);
    });
  };

  const triggerSubmit = async () => {
    if (isSubmitting) return;
    const trimmed = prompt.trim();
    if (!trimmed && attachments.length === 0) return;

    const currentAttachments = [...attachments];
    setAttachmentError(null);
    setTriggerType(null);
    setIsSubmitting(true);

    try {
      const ok = await onSubmit?.({ text: trimmed, attachments: currentAttachments });
      if (ok !== false) {
        setPrompt('');
        currentAttachments.forEach((a) => {
          if (a.previewUrl) URL.revokeObjectURL(a.previewUrl);
        });
        setAttachments([]);
      }
    } catch {
      // Preserve prompt and attachments for retry
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleStop = () => {
    setIsSubmitting(false);
    onStop?.();
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDraggingOver(false);
    addFiles(e.dataTransfer?.files);
  };

  return (
    <ComposerContext.Provider
      value={{
        prompt,
        handlePromptChange,
        attachments,
        addAttachment,
        addFiles,
        attachmentError,
        removeAttachment,
        isSubmitting,
        triggerSubmit,
        handleStop,
        triggerType,
        setTriggerType,
        filteredTriggers,
        selectedTriggerIndex,
        setSelectedTriggerIndex,
        applyTriggerItem,
        textareaRef,
        model,
        setModel,
        effort,
        setEffort,
        webSearch,
        setWebSearch,
        memoryEnabled,
        setMemoryEnabled,
        approvalMode,
        setApprovalMode,
        darkMode,
        sendWithEnter,
        availableModels,
        agents,
        selectedAgentId,
        onSelectAgent
      }}
    >
      <div
        role="region"
        aria-label={ariaLabel}
        onDragOver={(e) => {
          e.preventDefault();
          setIsDraggingOver(true);
        }}
        onDragLeave={() => setIsDraggingOver(false)}
        onDrop={handleDrop}
        className={`relative rounded-2xl border transition-all ${
          isDraggingOver
            ? 'border-[#5b9cf6] ring-2 ring-[#5b9cf6]/30'
            : darkMode
            ? 'bg-[#1c1c1e] border-[#2c2c30] focus-within:border-[#3e3e45]'
            : 'bg-white border-zinc-200 shadow-sm focus-within:border-zinc-400'
        }`}
      >
        {children}
      </div>
    </ComposerContext.Provider>
  );
}

export function ComposerAttachments() {
  const { attachments, removeAttachment, attachmentError, darkMode } = useContext(ComposerContext);
  if ((!attachments || attachments.length === 0) && !attachmentError) return null;

  return (
    <div className="px-3 pt-2.5 space-y-1.5">
      {attachmentError && (
        <div className="text-[11px] text-rose-400">{attachmentError}</div>
      )}
      {attachments && attachments.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          {attachments.map((att) =>
            att.kind === 'image' && att.previewUrl ? (
              <div
                key={att.id}
                className={`relative group rounded-lg overflow-hidden border shrink-0 ${
                  darkMode ? 'border-[#34343a] bg-[#26262a]' : 'border-zinc-200 bg-zinc-100'
                }`}
              >
                <img
                  src={att.previewUrl}
                  alt={att.name || att.label}
                  className="w-12 h-12 object-cover block"
                />
                <button
                  type="button"
                  onClick={() => removeAttachment(att.id)}
                  aria-label={`Remove ${att.name || att.label}`}
                  className="absolute top-0.5 right-0.5 w-4 h-4 rounded-full bg-black/70 text-zinc-200 hover:text-white flex items-center justify-center"
                >
                  <X className="w-2.5 h-2.5" />
                </button>
              </div>
            ) : (
              <span
                key={att.id}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium shrink-0 border ${
                  darkMode ? 'bg-[#26262a] border-[#34343a] text-zinc-200' : 'bg-zinc-100 border-zinc-200 text-zinc-800'
                }`}
              >
                {att.kind === 'url' ? <Link2 className="w-3 h-3 text-[#5b9cf6]" /> : <FileCode className="w-3 h-3 text-emerald-400" />}
                <span className="max-w-[140px] truncate">{att.name || att.label}</span>
                {att.size ? (
                  <span className="text-[10px] text-zinc-400">{formatBytes(att.size)}</span>
                ) : null}
                <button type="button" onClick={() => removeAttachment(att.id)} aria-label={`Remove ${att.name || att.label}`} className="text-zinc-400 hover:text-white ml-0.5">
                  <X className="w-3 h-3" />
                </button>
              </span>
            )
          )}
        </div>
      )}
    </div>
  );
}

export function ComposerInput({ children, placeholder = 'Ask anything...', 'aria-label': ariaLabel = 'Prompt' }) {
  const {
    prompt,
    handlePromptChange,
    triggerSubmit,
    triggerType,
    setTriggerType,
    filteredTriggers,
    selectedTriggerIndex,
    setSelectedTriggerIndex,
    applyTriggerItem,
    textareaRef,
    darkMode,
    sendWithEnter
  } = useContext(ComposerContext);

  React.useLayoutEffect(() => {
    const el = textareaRef?.current;
    if (!el) return;
    el.style.height = 'auto';
    const maxHeight = 144;
    const nextHeight = Math.min(el.scrollHeight, maxHeight);
    el.style.height = `${nextHeight}px`;
    el.style.overflowY = el.scrollHeight > maxHeight ? 'auto' : 'hidden';
  }, [prompt, textareaRef]);

  const handleKeyDown = (e) => {
    if (triggerType && filteredTriggers.length > 0) {
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        setSelectedTriggerIndex((prev) => (prev + 1) % filteredTriggers.length);
        return;
      }
      if (e.key === 'ArrowUp') {
        e.preventDefault();
        setSelectedTriggerIndex((prev) => (prev - 1 + filteredTriggers.length) % filteredTriggers.length);
        return;
      }
      if (e.key === 'Enter' || e.key === 'Tab') {
        e.preventDefault();
        applyTriggerItem(filteredTriggers[selectedTriggerIndex]);
        return;
      }
      if (e.key === 'Escape') {
        e.preventDefault();
        setTriggerType(null);
        return;
      }
    }

    if (sendWithEnter) {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        triggerSubmit();
      }
    } else if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
      e.preventDefault();
      triggerSubmit();
    }
  };

  return (
    <div className="relative px-3.5 pt-2.5 pb-1.5">
      {children}
      <textarea
        ref={textareaRef}
        rows={1}
        value={prompt}
        aria-label={ariaLabel}
        onChange={(e) => handlePromptChange(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder={placeholder}
        className={`w-full resize-none bg-transparent text-[13px] sm:text-sm leading-relaxed outline-none max-h-36 ${
          darkMode ? 'text-[#f4f4f5] placeholder-[#7c7c84]' : 'text-zinc-900 placeholder-zinc-400'
        }`}
      />
    </div>
  );
}

export function ComposerTriggerMenu() {
  const { triggerType, filteredTriggers, selectedTriggerIndex, applyTriggerItem, darkMode } = useContext(ComposerContext);
  if (!triggerType || filteredTriggers.length === 0) return null;

  return (
    <div
      className={`absolute left-3 right-3 sm:right-auto sm:w-72 bottom-full mb-2 rounded-xl border shadow-2xl py-1.5 z-40 ${
        darkMode ? 'bg-[#202023] border-[#323238] text-zinc-200' : 'bg-white border-zinc-200 text-zinc-800'
      }`}
    >
      <div className="px-3 py-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
        {triggerType === '@' ? 'Workspace Files' : 'Slash Commands'}
      </div>
      {filteredTriggers.map((item, idx) => {
        const active = idx === selectedTriggerIndex;
        return (
          <button
            key={item.value}
            type="button"
            onClick={() => applyTriggerItem(item)}
            className={`w-full flex items-center justify-between px-3 py-1.5 text-left text-xs transition-colors ${
              active ? (darkMode ? 'bg-[#2c2c32] text-white' : 'bg-zinc-100 text-zinc-950') : 'hover:bg-[#26262b]'
            }`}
          >
            <div className="flex items-center gap-2 min-w-0">
              {triggerType === '@' ? (
                <AtSign className="w-3.5 h-3.5 text-[#5b9cf6] shrink-0" />
              ) : (
                <Command className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
              )}
              <span className="font-mono font-medium truncate">{item.label}</span>
            </div>
            <span className="text-[11px] text-zinc-500 truncate ml-2">{item.description}</span>
          </button>
        );
      })}
    </div>
  );
}

export function ComposerAttach() {
  const { addFiles, darkMode } = useContext(ComposerContext);
  const [open, setOpen] = useState(false);
  const [modelSearch, setModelSearch] = useState('');
  const containerRef = useRef(null);
  const fileInputRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    const onOutside = (e) => {
      if (containerRef.current && !containerRef.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener('mousedown', onOutside);
    return () => document.removeEventListener('mousedown', onOutside);
  }, [open]);

  return (
    <div ref={containerRef} className="relative shrink-0">
      <input
        ref={fileInputRef}
        type="file"
        multiple
        accept={_ACCEPT_ATTR}
        className="hidden"
        onChange={(e) => {
          addFiles(e.target.files);
          e.target.value = '';
          setOpen(false);
        }}
      />
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        title="Attach files or context"
        className={`w-8 h-8 rounded-full flex items-center justify-center transition-colors ${
          darkMode ? 'text-zinc-400 hover:text-white hover:bg-[#2a2a2f]' : 'text-zinc-600 hover:text-zinc-900 hover:bg-zinc-100'
        }`}
      >
        <Plus className="w-4 h-4" />
      </button>

      {open && (
        <div
          className={`fixed sm:absolute left-2.5 right-2.5 sm:left-0 sm:right-auto sm:w-64 bottom-20 sm:bottom-full sm:mb-2 rounded-2xl border shadow-2xl py-1.5 z-40 text-xs ${
            darkMode ? 'bg-[#202023] border-[#323238] text-zinc-200' : 'bg-white border-zinc-200 text-zinc-800'
          }`}
        >
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className={`w-full flex items-center gap-2.5 px-3.5 py-2 text-left ${darkMode ? 'hover:bg-[#2a2a2f]' : 'hover:bg-zinc-100'}`}
          >
            <FileText className="w-3.5 h-3.5 text-[#5b9cf6]" />
            <span>Upload files from device...</span>
          </button>
          <button
            type="button"
            onClick={() => {
              addAttachment('Lines 12–40 of auth.ts', 'snippet');
              setOpen(false);
            }}
            className={`w-full flex items-center gap-2.5 px-3.5 py-2 text-left ${darkMode ? 'hover:bg-[#2a2a2f]' : 'hover:bg-zinc-100'}`}
          >
            <FileCode className="w-3.5 h-3.5 text-emerald-400" />
            <span>Attach active selection</span>
          </button>
          <button
            type="button"
            onClick={() => {
              addAttachment('nextjs.org/docs/app/ro...', 'url');
              setOpen(false);
            }}
            className={`w-full flex items-center gap-2.5 px-3.5 py-2 text-left ${darkMode ? 'hover:bg-[#2a2a2f]' : 'hover:bg-zinc-100'}`}
          >
            <Link2 className="w-3.5 h-3.5 text-amber-400" />
            <span>Add Next.js App Router docs</span>
          </button>
        </div>
      )}
    </div>
  );
}

export function ComposerModelSelector() {
  const {
    model,
    setModel,
    effort,
    setEffort,
    webSearch,
    setWebSearch,
    memoryEnabled,
    setMemoryEnabled,
    availableModels,
    darkMode
  } = useContext(ComposerContext);

  const [open, setOpen] = useState(false);
  const [modelSearch, setModelSearch] = useState('');
  const containerRef = useRef(null);
  const ModelIcon = model?.icon || Sparkles;

  useEffect(() => {
    if (!open) return;
    const onOutside = (e) => {
      if (containerRef.current && !containerRef.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener('mousedown', onOutside);
    return () => document.removeEventListener('mousedown', onOutside);
  }, [open]);

  const filteredModels = availableModels.filter((m) => {
    const q = modelSearch.trim().toLowerCase();
    if (!q) return true;
    return (m.name || '').toLowerCase().includes(q) || (m.id || '').toLowerCase().includes(q);
  });
  const providers = Array.from(new Set(filteredModels.map((m) => m.provider)));

  return (
    <div ref={containerRef} className="relative min-w-0">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full text-xs font-medium transition-colors max-w-full ${
          darkMode
            ? 'bg-[#26262a] hover:bg-[#2e2e34] text-zinc-200 border border-[#323238]'
            : 'bg-zinc-100 hover:bg-zinc-200 text-zinc-800 border border-zinc-200'
        }`}
      >
        <ModelIcon className="w-3.5 h-3.5 shrink-0" />
        <span className="truncate">{model.name}</span>
        <span className="hidden md:inline text-zinc-500">· {effort}</span>
        <ChevronDown className="w-3.5 h-3.5 text-zinc-400 shrink-0" />
      </button>

      {open && (
        <div
          className={`fixed sm:absolute left-2.5 right-2.5 sm:left-0 sm:right-auto sm:w-72 bottom-20 sm:bottom-full sm:mb-2 rounded-2xl border shadow-2xl p-2 z-40 text-xs ${
            darkMode ? 'bg-[#202023] border-[#323238] text-zinc-200' : 'bg-white border-zinc-200 text-zinc-800'
          }`}
        >
          <div className="px-1.5 pb-2 mb-1.5 border-b border-[#2e2e34]">
            <input
              type="text"
              value={modelSearch}
              onChange={(e) => setModelSearch(e.target.value)}
              placeholder="Search models..."
              className={`w-full px-2.5 py-1.5 rounded-lg border text-xs outline-none ${
                darkMode
                  ? 'bg-[#161618] border-[#323238] text-white placeholder-zinc-500'
                  : 'bg-zinc-50 border-zinc-200 text-zinc-900 placeholder-zinc-400'
              }`}
            />
          </div>
          <div className="max-h-56 overflow-y-auto pr-0.5">
          {providers.map((providerName) => (
            <div key={providerName} className="mb-1.5">
              <div className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">{providerName}</div>
              {filteredModels
                .filter((m) => m.provider === providerName)
                .map((m) => {
                  const Icon = m?.icon || Sparkles;
                  const active = m.id === model.id;
                  return (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => {
                        setModel(m);
                        setOpen(false);
                      }}
                      className={`w-full flex items-center justify-between px-2.5 py-2 rounded-xl transition-colors ${
                        active
                          ? darkMode
                            ? 'bg-[#2c2c32] text-white'
                            : 'bg-zinc-100 text-zinc-950 font-medium'
                          : darkMode
                          ? 'hover:bg-[#27272c]'
                          : 'hover:bg-zinc-50'
                      }`}
                    >
                      <span className="flex items-center gap-2">
                        <Icon className="w-3.5 h-3.5" />
                        <span>{m.name}</span>
                      </span>
                      {active && <Check className="w-3.5 h-3.5 text-[#5b9cf6]" />}
                    </button>
                  );
                })}
            </div>
          ))}
          {filteredModels.length === 0 && (
            <div className="px-2.5 py-3 text-center text-zinc-500">No models found</div>
          )}
          </div>

          <div className="my-1.5 border-t border-[#2c2c32]" />
          <div className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">Effort</div>
          <div className="space-y-0.5 mb-2">
            {EFFORT_OPTIONS.map((lvl) => {
              const active = effort === lvl;
              return (
                <button
                  key={lvl}
                  type="button"
                  onClick={() => setEffort(lvl)}
                  className={`w-full flex items-center justify-between px-2.5 py-1.5 rounded-xl transition-colors ${
                    active
                      ? darkMode
                        ? 'bg-[#2c2c32] text-white'
                        : 'bg-zinc-100 text-zinc-950 font-medium'
                      : darkMode
                      ? 'hover:bg-[#27272c]'
                      : 'hover:bg-zinc-50'
                  }`}
                >
                  <span>{lvl}</span>
                  {active && <Check className="w-3.5 h-3.5 text-[#5b9cf6]" />}
                </button>
              );
            })}
          </div>

          <div className="my-1.5 border-t border-[#2c2c32]" />
          <div className="px-2.5 py-1.5 flex items-center justify-between">
            <span>Web search</span>
            <SettingsToggle checked={webSearch} onChange={setWebSearch} />
          </div>
          <div className="px-2.5 py-1.5 flex items-center justify-between">
            <span>Memory</span>
            <SettingsToggle checked={memoryEnabled} onChange={setMemoryEnabled} />
          </div>
        </div>
      )}
    </div>
  );
}

export function ComposerApprovalSelector() {
  const { approvalMode, setApprovalMode, darkMode } = useContext(ComposerContext);
  const [open, setOpen] = useState(false);
  const [modelSearch, setModelSearch] = useState('');
  const containerRef = useRef(null);
  const current = APPROVAL_OPTIONS.find((a) => a.id === approvalMode) || APPROVAL_OPTIONS[0];

  useEffect(() => {
    if (!open) return;
    const onOutside = (e) => {
      if (containerRef.current && !containerRef.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener('mousedown', onOutside);
    return () => document.removeEventListener('mousedown', onOutside);
  }, [open]);

  return (
    <div ref={containerRef} className="relative shrink-0">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full text-xs font-medium transition-colors border ${
          current.risky
            ? 'bg-rose-500/10 border-rose-500/30 text-rose-400'
            : darkMode
            ? 'bg-[#26262a] hover:bg-[#2e2e34] border-[#323238] text-zinc-200'
            : 'bg-zinc-100 hover:bg-zinc-200 border-zinc-200 text-zinc-700'
        }`}
      >
        <Shield className="w-3.5 h-3.5 shrink-0" />
        <span className="sm:hidden">{current.shortLabel}</span>
        <span className="hidden sm:inline">{current.label}</span>
      </button>

      {open && (
        <div
          className={`fixed sm:absolute left-2.5 right-2.5 sm:left-0 sm:right-auto sm:w-72 bottom-20 sm:bottom-full sm:mb-2 rounded-2xl border shadow-2xl p-2 z-40 text-xs ${
            darkMode ? 'bg-[#202023] border-[#323238] text-zinc-200' : 'bg-white border-zinc-200 text-zinc-800'
          }`}
        >
          <div className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">Approvals</div>
          <div className="space-y-1 mt-1">
            {APPROVAL_OPTIONS.map((opt) => {
              const active = approvalMode === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => {
                    setApprovalMode(opt.id);
                    setOpen(false);
                  }}
                  className={`w-full flex items-center justify-between px-2.5 py-2 rounded-xl text-left transition-colors ${
                    active
                      ? darkMode
                        ? 'bg-[#2c2c32] text-white'
                        : 'bg-zinc-100 text-zinc-950'
                      : darkMode
                      ? 'hover:bg-[#27272c]'
                      : 'hover:bg-zinc-50'
                  }`}
                >
                  <div className="flex items-start gap-2 min-w-0">
                    <span className="w-4 mt-0.5 shrink-0 flex items-center justify-center">
                      {active && <Check className="w-3.5 h-3.5 text-[#5b9cf6]" />}
                    </span>
                    <div className="min-w-0">
                      <div className="font-medium text-white">{opt.label}</div>
                      <div className="text-[11px] text-zinc-400 mt-0.5">{opt.description}</div>
                    </div>
                  </div>
                  {opt.risky && <span className="text-[11px] font-semibold text-rose-400 shrink-0 ml-2">Risky</span>}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}

export function ComposerMic() {
  const { prompt, handlePromptChange, darkMode } = useContext(ComposerContext);
  const [dictating, setDictating] = useState(false);

  const toggleDictation = () => {
    if (dictating) {
      setDictating(false);
      return;
    }
    setDictating(true);
    setTimeout(() => {
      setDictating(false);
      handlePromptChange(prompt ? `${prompt} Check auth middleware cookies` : 'Check auth middleware cookies');
    }, 900);
  };

  return (
    <button
      type="button"
      onClick={toggleDictation}
      title="Dictate into prompt"
      className={`w-8 h-8 rounded-full flex items-center justify-center transition-colors ${
        dictating
          ? 'bg-sky-500/20 text-sky-400 animate-pulse'
          : darkMode
          ? 'text-zinc-400 hover:text-white hover:bg-[#2a2a2f]'
          : 'text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100'
      }`}
    >
      <Mic className="w-4 h-4" />
    </button>
  );
}

export function ComposerSubmit() {
  const { prompt, attachments, isSubmitting, triggerSubmit, darkMode } = useContext(ComposerContext);
  if (isSubmitting) return null;
  const canSend = prompt.trim().length > 0 || attachments.length > 0;

  return (
    <button
      type="button"
      onClick={triggerSubmit}
      disabled={!canSend}
      aria-label="Send prompt"
      className={`w-8 h-8 rounded-full flex items-center justify-center transition-all ${
        canSend
          ? darkMode
            ? 'bg-[#e4e4e7] hover:bg-white text-[#121214]'
            : 'bg-zinc-900 hover:bg-zinc-800 text-white'
          : darkMode
          ? 'bg-[#3f3f46] text-[#18181b] cursor-not-allowed'
          : 'bg-zinc-200 text-zinc-400 cursor-not-allowed'
      }`}
    >
      <ArrowUp className="w-4 h-4 stroke-[2.25]" />
    </button>
  );
}

export function ComposerStop() {
  const { isSubmitting, handleStop } = useContext(ComposerContext);
  if (!isSubmitting) return null;

  return (
    <button
      type="button"
      onClick={handleStop}
      aria-label="Stop generation"
      className="w-8 h-8 rounded-full bg-rose-500 hover:bg-rose-400 text-white flex items-center justify-center transition-colors"
    >
      <Square className="w-3.5 h-3.5 fill-current" />
    </button>
  );
}


export function ComposerAgentSelector() {
  const { agents = [], selectedAgentId = '', onSelectAgent, darkMode } = useContext(ComposerContext);
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    if (!open) return;
    const onOutside = (e) => {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener('mousedown', onOutside);
    return () => document.removeEventListener('mousedown', onOutside);
  }, [open]);

  if (!agents || agents.length === 0) return null;
  const activeAgent = agents.find((a) => a.id === selectedAgentId) || null;

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium transition-colors ${
          darkMode ? 'text-zinc-300 hover:bg-[#232327]' : 'text-zinc-700 hover:bg-zinc-100'
        }`}
        title="Select Pi Agent"
      >
        <Bot className="w-3.5 h-3.5 text-[#5b9cf6]" />
        <span className="max-w-[110px] truncate">{activeAgent ? activeAgent.name : 'Default Agent'}</span>
        <ChevronDown className="w-3 h-3 text-zinc-500" />
      </button>

      {open && (
        <div
          className={`absolute left-0 bottom-full mb-2 w-60 rounded-xl border p-1 shadow-xl z-40 ${
            darkMode ? 'bg-[#1f1f24] border-[#303037]' : 'bg-white border-zinc-200'
          }`}
        >
          <button
            type="button"
            onClick={() => {
              onSelectAgent?.('');
              setOpen(false);
            }}
            className={`w-full text-left px-2.5 py-1.5 rounded-lg text-xs flex items-center justify-between ${
              !selectedAgentId
                ? darkMode ? 'bg-[#2a2a32] text-white' : 'bg-zinc-100 text-zinc-900'
                : darkMode ? 'text-zinc-300 hover:bg-[#26262d]' : 'text-zinc-700 hover:bg-zinc-50'
            }`}
          >
            <span>Default Agent</span>
            {!selectedAgentId && <Check className="w-3.5 h-3.5 text-[#5b9cf6]" />}
          </button>
          {agents.map((ag) => (
            <button
              key={ag.id}
              type="button"
              onClick={() => {
                onSelectAgent?.(ag.id);
                setOpen(false);
              }}
              className={`w-full text-left px-2.5 py-1.5 rounded-lg text-xs flex items-center justify-between gap-2 ${
                selectedAgentId === ag.id
                  ? darkMode ? 'bg-[#2a2a32] text-white' : 'bg-zinc-100 text-zinc-900'
                  : darkMode ? 'text-zinc-300 hover:bg-[#26262d]' : 'text-zinc-700 hover:bg-zinc-50'
              }`}
            >
              <div className="min-w-0">
                <div className="truncate font-medium">{ag.name}</div>
                {(ag.provider || ag.model) && (
                  <div className="text-[10px] font-mono text-zinc-500 truncate">
                    {[ag.provider, ag.model].filter(Boolean).join(' / ')}
                  </div>
                )}
              </div>
              {selectedAgentId === ag.id && <Check className="w-3.5 h-3.5 text-[#5b9cf6] shrink-0" />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
