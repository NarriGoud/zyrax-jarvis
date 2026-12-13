import React, { useState, useEffect, useMemo } from 'react';
import { Check, Eye, EyeOff, Plus, RefreshCw, Search, ShieldCheck, X } from 'lucide-react';
import { usePiAgentRuntime } from '../../hooks/usePiAgentRuntime.js';

const PI_SUPPORTED_SUBSCRIPTIONS = [
  { name: 'Anthropic (Claude Pro/Max)', id: 'anthropic', auth_type: 'oauth_or_cli' },
  { name: 'GitHub Copilot', id: 'github-copilot', auth_type: 'oauth_or_cli' },
  { name: 'Kimi Code (subscription)', id: 'kimi-code', auth_type: 'oauth_or_cli' },
  { name: 'Meta (Muse subscription)', id: 'meta', auth_type: 'oauth_or_cli' },
  { name: 'OpenAI (ChatGPT subscription)', id: 'openai-codex', auth_type: 'oauth_or_cli' },
  { name: 'ChatGPT Plus/Pro (legacy)', id: 'chatgpt-legacy', auth_type: 'oauth_or_cli' },
  { name: 'OpenRouter OAuth', id: 'openrouter', auth_type: 'oauth_or_cli' },
  { name: 'Radius', id: 'radius', auth_type: 'oauth_or_cli' },
  { name: 'xAI (Grok/X subscription)', id: 'xai', auth_type: 'oauth_or_cli' }
];

const PI_SUPPORTED_API_KEY_PROVIDERS = [
  { name: 'Amazon Bedrock', id: 'amazon-bedrock', model_count: 206 },
  { name: 'Ant Ling', id: 'ant-ling', model_count: 5 },
  { name: 'Anthropic', id: 'anthropic', model_count: 16 },
  { name: 'Azure', id: 'azure', model_count: 42 },
  { name: 'Baseten', id: 'baseten', model_count: 13 },
  { name: 'Cerebras', id: 'cerebras', model_count: 2 },
  { name: 'Cloudflare AI Gateway', id: 'cloudflare-ai-gateway', model_count: 56 },
  { name: 'Cloudflare Workers AI', id: 'cloudflare-workers-ai', model_count: 13 },
  { name: 'DeepSeek', id: 'deepseek', model_count: 2 },
  { name: 'Fireworks', id: 'fireworks', model_count: 43 },
  { name: 'GitHub Copilot', id: 'github-copilot', model_count: 33 },
  { name: 'Google', id: 'google', model_count: 24 },
  { name: 'Google Vertex AI', id: 'google-vertex-ai', model_count: 14 },
  { name: 'OpenAI', id: 'openai', model_count: 28 }
];

export function PiModelsProvidersView({ darkMode = true, mode = 'models' }) {
  const { getPiModels, getPiProviders, setPiDefaultModel } = usePiAgentRuntime();

  const [providers, setProviders] = useState([]);
  const [models, setModels] = useState([]);
  const [defaultProvider, setDefaultProvider] = useState('');
  const [defaultModel, setDefaultModel] = useState('');
  const [selectedProvider, setSelectedProvider] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const [statusNote, setStatusNote] = useState('');
  const [showAddProvider, setShowAddProvider] = useState(false);
  const [providerSearch, setProviderSearch] = useState('');
  const [showKey, setShowKey] = useState(false);
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [pendingProvider, setPendingProvider] = useState(null);

  const loadData = async (refresh = false) => {
    try {
      if (refresh) setRefreshing(true);
      else setLoading(true);
      setError('');
      const [provRes, modRes] = await Promise.all([getPiProviders(), getPiModels(refresh)]);
      const provList = provRes?.providers || [];
      const modList = modRes?.models || [];
      setProviders(provList);
      setModels(modList);
      setDefaultProvider(modRes?.default_provider || provRes?.default_provider || '');
      setDefaultModel(modRes?.default_model || '');
      setSelectedProvider((prev) => {
        if (prev && provList.some((p) => p.name === prev)) return prev;
        return modRes?.default_provider || provList[0]?.name || '';
      });
    } catch (err) {
      setError(err?.message || 'Failed to load Pi providers and models');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadData(false);
  }, []);

  const activeProviderObj = useMemo(() => {
    const live = providers.find((p) => p.name === selectedProvider);
    if (live) return live;
    if (pendingProvider && (pendingProvider.id === selectedProvider || pendingProvider.name === selectedProvider)) {
      return {
        name: pendingProvider.name,
        id: pendingProvider.id,
        configured: false,
        model_count: pendingProvider.model_count || 0,
        auth_type: pendingProvider.auth_type || 'api_key_or_cli'
      };
    }
    return null;
  }, [providers, selectedProvider, pendingProvider]);

  const providerModels = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return models.filter((m) => {
      if (selectedProvider && m.provider !== selectedProvider) return false;
      if (!q) return true;
      return (
        (m.name || '').toLowerCase().includes(q) ||
        (m.id || '').toLowerCase().includes(q)
      );
    });
  }, [models, selectedProvider, searchQuery]);

  const filteredSubscriptions = useMemo(() => {
    const q = providerSearch.trim().toLowerCase();
    return PI_SUPPORTED_SUBSCRIPTIONS.filter((p) => !q || p.name.toLowerCase().includes(q) || p.id.toLowerCase().includes(q));
  }, [providerSearch]);

  const filteredApiKeyProviders = useMemo(() => {
    const q = providerSearch.trim().toLowerCase();
    const liveMap = new Map(providers.map((p) => [p.name.toLowerCase(), p]));
    return PI_SUPPORTED_API_KEY_PROVIDERS.map((p) => {
      const live = liveMap.get(p.id.toLowerCase()) || liveMap.get(p.name.toLowerCase());
      return live ? { ...p, model_count: live.model_count ?? p.model_count, configured: live.configured } : p;
    }).filter((p) => !q || p.name.toLowerCase().includes(q) || p.id.toLowerCase().includes(q));
  }, [providers, providerSearch]);

  const handleSetDefault = async (model) => {
    try {
      setStatusNote('');
      const res = await setPiDefaultModel({ provider: model.provider, modelId: model.id });
      setDefaultProvider(res.default_provider);
      setDefaultModel(res.default_model);
      setStatusNote(res.note || 'Default model updated in .pi/settings.json.');
    } catch (err) {
      setError(err?.message || 'Failed to update default model');
    }
  };

  const cardSurface = darkMode ? 'bg-[#171719] border-[#26262a]' : 'bg-white border-zinc-200';
  const sidebarSurface = darkMode ? 'bg-[#121214] border-[#242428]' : 'bg-zinc-50 border-zinc-200';
  const mutedText = darkMode ? 'text-[#8e8e93]' : 'text-zinc-500';

  return (
    <div className="flex flex-col h-full min-h-0 gap-3">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold">
            {mode === 'providers' ? 'Pi Providers & Authentication' : 'Pi Models & Provider Catalog'}
          </h3>
          <p className={`text-xs ${mutedText}`}>
            Live configuration from Pi Agent Runtime ({defaultProvider || '—'} / {defaultModel || '—'})
          </p>
        </div>
        <button
          type="button"
          onClick={() => loadData(true)}
          disabled={refreshing}
          className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs border transition ${
            darkMode ? 'border-[#2c2c32] hover:bg-[#1f1f24]' : 'border-zinc-200 hover:bg-zinc-100'
          }`}
        >
          <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
          Refresh Catalog
        </button>
      </div>

      {error && (
        <div className="px-3 py-2 rounded-lg text-xs bg-red-500/10 border border-red-500/30 text-red-400">
          {error}
        </div>
      )}
      {statusNote && (
        <div className="px-3 py-2 rounded-lg text-xs bg-emerald-500/10 border border-emerald-500/30 text-emerald-400">
          {statusNote}
        </div>
      )}

      {loading ? (
        <div className={`text-xs py-8 text-center ${mutedText}`}>Loading Pi provider & model catalog...</div>
      ) : (
        <div className="flex h-[calc(85dvh-210px)] min-h-[340px] border rounded-xl overflow-hidden border-[#26262a]">
          {/* Left Provider Sidebar */}
          <div className={`w-64 shrink-0 border-r flex flex-col ${sidebarSurface}`}>
            <div className="flex-1 overflow-y-auto p-2 space-y-1">
              {providers.map((p) => {
                const active = p.name === selectedProvider;
                return (
                  <button
                    key={p.name}
                    type="button"
                    onClick={() => setSelectedProvider(p.name)}
                    className={`w-full flex items-center justify-between px-2.5 py-2 rounded-lg text-xs text-left transition ${
                      active
                        ? darkMode
                          ? 'bg-[#222228] text-white font-medium'
                          : 'bg-zinc-200 text-zinc-900 font-medium'
                        : darkMode
                        ? 'text-zinc-300 hover:bg-[#1a1a1f]'
                        : 'text-zinc-700 hover:bg-zinc-100'
                    }`}
                  >
                    <span className="flex items-center gap-2 truncate">
                      <span
                        className={`w-2 h-2 rounded-full shrink-0 ${
                          p.configured ? 'bg-emerald-400' : 'bg-zinc-500'
                        }`}
                      />
                      <span className="truncate">{p.name}</span>
                    </span>
                    <span className={`text-[10px] ${mutedText}`}>{p.model_count}</span>
                  </button>
                );
              })}
            </div>
            <div className="p-2 border-t border-[#242428]">
              <button
                type="button"
                onClick={() => setShowAddProvider(true)}
                className={`w-full flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs border transition ${
                  darkMode ? 'border-[#2c2c32] hover:bg-[#1f1f24]' : 'border-zinc-200 hover:bg-zinc-100'
                }`}
              >
                <Plus className="w-3.5 h-3.5" />
                Add Provider
              </button>
            </div>
          </div>

          {/* Right Provider Configuration & Available Models */}
          <div className={`flex-1 flex flex-col min-h-0 overflow-hidden p-3.5 space-y-4 ${cardSurface}`}>
            {activeProviderObj ? (
              <>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold">{activeProviderObj.name}</span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] border ${
                        activeProviderObj.configured
                          ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
                          : 'bg-zinc-800 text-zinc-400 border-zinc-700'
                      }`}
                    >
                      {activeProviderObj.configured ? 'Default Provider' : 'Available'}
                    </span>
                  </div>
                  <span className={`text-[11px] flex items-center gap-1 ${mutedText}`}>
                    <ShieldCheck className="w-3.5 h-3.5" />
                    Managed by Pi CLI (`pi auth`)
                  </span>
                </div>

                {/* API Key / Auth Panel (Pi Web style) */}
                <div className={`p-3.5 rounded-xl border text-xs space-y-2.5 ${sidebarSurface}`}>
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-semibold tracking-wider uppercase text-zinc-400">
                      {activeProviderObj.auth_type === 'oauth_or_cli' ? 'OAUTH / SUBSCRIPTION' : 'API KEY'}
                    </span>
                    <span className={`text-[11px] flex items-center gap-1.5 ${activeProviderObj.configured ? 'text-emerald-400' : 'text-zinc-400'}`}>
                      <span className={`w-1.5 h-1.5 rounded-full ${activeProviderObj.configured ? 'bg-emerald-400' : 'bg-zinc-500'}`} />
                      {activeProviderObj.configured ? 'configured' : 'not configured'}
                    </span>
                  </div>
                  <p className={mutedText}>
                    {activeProviderObj.configured
                      ? `Credentials for ${activeProviderObj.name} are configured in Pi.`
                      : `Enter your ${activeProviderObj.name} API key to enable ${activeProviderObj.model_count || 0} models.`}
                  </p>
                  <div className="flex items-center gap-2">
                    <div className="relative flex-1">
                      <input
                        type={showKey ? 'text' : 'password'}
                        value={apiKeyInput}
                        onChange={(e) => setApiKeyInput(e.target.value)}
                        placeholder={activeProviderObj.configured ? '••••••••••••••••' : 'sk-...'}
                        className={`w-full pl-3 pr-9 py-1.5 rounded-lg border text-xs font-mono outline-none ${
                          darkMode ? 'bg-[#141416] border-[#2c2c32] text-white' : 'bg-white border-zinc-200 text-zinc-900'
                        }`}
                      />
                      <button
                        type="button"
                        onClick={() => setShowKey((s) => !s)}
                        className={`absolute right-2.5 top-1.5 ${mutedText} hover:text-white`}
                      >
                        {showKey ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                      </button>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setStatusNote(
                          `Interactive credential saving is not exposed by Pi RPC. Run \`pi auth login --provider ${activeProviderObj.id || activeProviderObj.name}\` in your terminal.`
                        );
                        setApiKeyInput('');
                      }}
                      className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition ${
                        darkMode ? 'bg-[#222228] border-[#2c2c34] hover:bg-[#2a2a32] text-zinc-200' : 'bg-zinc-200 border-zinc-300 text-zinc-900'
                      }`}
                    >
                      Save
                    </button>
                  </div>
                </div>

                {/* Available Models */}
                <div className="flex-1 flex flex-col min-h-0 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold">
                      Available Models ({providerModels.length})
                    </span>
                    <div className="relative w-48">
                      <Search className={`w-3.5 h-3.5 absolute left-2.5 top-2 ${mutedText}`} />
                      <input
                        type="text"
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        placeholder="Filter models..."
                        className={`w-full pl-8 pr-2.5 py-1 rounded-lg text-xs border outline-none ${
                          darkMode
                            ? 'bg-[#121214] border-[#2c2c32] text-white'
                            : 'bg-white border-zinc-200 text-zinc-900'
                        }`}
                      />
                    </div>
                  </div>

                  <div className="flex-1 min-h-0 space-y-1.5 overflow-y-auto pr-1">
                    {providerModels.map((m) => {
                      const isDefault =
                        m.provider === defaultProvider && m.id === defaultModel;
                      return (
                        <div
                          key={`${m.provider}/${m.id}`}
                          className={`flex items-center justify-between px-3 py-2 rounded-lg border text-xs ${sidebarSurface}`}
                        >
                          <div className="min-w-0">
                            <div className="font-medium truncate">{m.name || m.id}</div>
                            <div className={`text-[11px] font-mono truncate ${mutedText}`}>
                              {m.id}
                              {m.context_window ? ` • ${m.context_window.toLocaleString()} ctx` : ''}
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() => handleSetDefault(m)}
                            disabled={isDefault}
                            className={`px-2.5 py-1 rounded-md text-[11px] font-medium transition shrink-0 ${
                              isDefault
                                ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 cursor-default'
                                : darkMode
                                ? 'bg-[#222228] hover:bg-[#2c2c34] text-zinc-200'
                                : 'bg-zinc-200 hover:bg-zinc-300 text-zinc-800'
                            }`}
                          >
                            {isDefault ? (
                              <span className="inline-flex items-center gap-1">
                                <Check className="w-3 h-3" /> Default
                              </span>
                            ) : (
                              'Set Default'
                            )}
                          </button>
                        </div>
                      );
                    })}
                    {providerModels.length === 0 && (
                      <div className={`text-xs py-4 text-center ${mutedText}`}>
                        No models match &ldquo;{searchQuery}&rdquo;.
                      </div>
                    )}
                  </div>
                </div>
              </>
            ) : (
              <div className={`text-xs py-8 text-center ${mutedText}`}>
                Select a provider from the sidebar.
              </div>
            )}
          </div>
        </div>
      )}

      {/* Add Provider Dialog (Pi Web style) */}
      {showAddProvider && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <div className="w-full max-w-4xl max-h-[85vh] rounded-2xl border border-[#2a2a30] bg-[#141416] text-zinc-200 shadow-2xl flex flex-col overflow-hidden">
            {/* Search Header */}
            <div className="flex items-center gap-2.5 px-4 py-3 border-b border-[#242428]">
              <Search className={`w-4 h-4 shrink-0 ${mutedText}`} />
              <input
                type="text"
                value={providerSearch}
                onChange={(e) => setProviderSearch(e.target.value)}
                placeholder="Search providers..."
                autoFocus
                className="flex-1 bg-transparent text-sm text-white placeholder-zinc-500 outline-none"
              />
              <button
                type="button"
                onClick={() => setShowAddProvider(false)}
                className="p-1 rounded-lg text-zinc-400 hover:text-white hover:bg-[#222228]"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Scrollable 3-Section Grid */}
            <div className="flex-1 overflow-y-auto p-4 space-y-5">
              {/* CUSTOM */}
              <div className="space-y-2">
                <div className="text-[11px] font-semibold tracking-wider uppercase text-zinc-400">
                  CUSTOM
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                  <button
                    type="button"
                    onClick={() => {
                      setStatusNote('Custom OpenAI/Anthropic-compatible endpoints can be configured in .pi/settings.json.');
                      setShowAddProvider(false);
                    }}
                    className="flex items-center justify-between p-3 rounded-xl border border-[#2a2a30] bg-[#18181c] hover:border-sky-500/60 hover:bg-[#1e1e24] text-left transition"
                  >
                    <div className="min-w-0 pr-2">
                      <div className="text-xs font-semibold text-white truncate">OpenAI / Anthropic compatible</div>
                      <div className="text-[11px] text-zinc-400 truncate">Custom endpoint format</div>
                    </div>
                    <div className="w-8 h-8 rounded-lg border border-[#2c2c34] bg-[#121214] flex items-center justify-center shrink-0 text-zinc-400">
                      <Plus className="w-4 h-4" />
                    </div>
                  </button>
                </div>
              </div>

              {/* SUBSCRIPTIONS */}
              {filteredSubscriptions.length > 0 && (
                <div className="space-y-2">
                  <div className="text-[11px] font-semibold tracking-wider uppercase text-zinc-400">
                    SUBSCRIPTIONS
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                    {filteredSubscriptions.map((p) => (
                      <button
                        key={p.name}
                        type="button"
                        onClick={() => {
                          setPendingProvider(p);
                          setSelectedProvider(p.id);
                          setApiKeyInput('');
                          setShowAddProvider(false);
                        }}
                        className="flex items-center justify-between p-3 rounded-xl border border-[#2a2a30] bg-[#18181c] hover:border-sky-500/60 hover:bg-[#1e1e24] text-left transition"
                      >
                        <div className="min-w-0 pr-2">
                          <div className="text-xs font-semibold text-white truncate">{p.name}</div>
                          <div className="text-[11px] text-zinc-400">OAuth</div>
                        </div>
                        <div className="w-8 h-8 rounded-lg border border-[#2c2c34] bg-[#121214] flex items-center justify-center shrink-0 text-xs font-bold text-zinc-300 uppercase">
                          {p.name.slice(0, 2)}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* API KEY */}
              {filteredApiKeyProviders.length > 0 && (
                <div className="space-y-2">
                  <div className="text-[11px] font-semibold tracking-wider uppercase text-zinc-400">
                    API KEY
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                    {filteredApiKeyProviders.map((p) => (
                      <button
                        key={p.name}
                        type="button"
                        onClick={() => {
                          setPendingProvider(p);
                          setSelectedProvider(p.id);
                          setApiKeyInput('');
                          setShowAddProvider(false);
                        }}
                        className="flex items-center justify-between p-3 rounded-xl border border-[#2a2a30] bg-[#18181c] hover:border-sky-500/60 hover:bg-[#1e1e24] text-left transition"
                      >
                        <div className="min-w-0 pr-2">
                          <div className="text-xs font-semibold text-white truncate">{p.name}</div>
                          <div className="text-[11px] text-zinc-400">{p.model_count} models</div>
                        </div>
                        <div className="w-8 h-8 rounded-lg border border-[#2c2c34] bg-[#121214] flex items-center justify-center shrink-0 text-xs font-bold text-zinc-300 uppercase">
                          {p.name.slice(0, 2)}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {filteredSubscriptions.length === 0 && filteredApiKeyProviders.length === 0 && (
                <div className="text-xs text-zinc-400 text-center py-6">
                  No providers match &ldquo;{providerSearch}&rdquo;.
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
