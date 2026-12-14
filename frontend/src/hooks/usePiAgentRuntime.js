import { useRef, useCallback } from 'react';
import { API_BASE_URL } from '../config/runtime.js';

/**
 * Pi Coding Agent Runtime Streaming Client
 * Connects the React UI to the ZYRAX FastAPI gateway (http://127.0.0.1:8787).
 */
export function usePiAgentRuntime({ baseUrl = API_BASE_URL } = {}) {
  const abortRef = useRef(null);

  const checkHealth = useCallback(async () => {
    const res = await fetch(`${baseUrl}/health`);
    if (!res.ok) throw new Error(`Health HTTP ${res.status}`);
    return res.json();
  }, [baseUrl]);

  const getSystemStatus = useCallback(async () => {
    const res = await fetch(`${baseUrl}/system/status`);
    if (!res.ok) throw new Error(`System status HTTP ${res.status}`);
    return res.json();
  }, [baseUrl]);

  const getAppSettings = useCallback(async () => {
    const res = await fetch(`${baseUrl}/settings/app`);
    if (!res.ok) throw new Error(`App settings HTTP ${res.status}`);
    return res.json();
  }, [baseUrl]);

  const patchAppSettings = useCallback(
    async (patch) => {
      const res = await fetch(`${baseUrl}/settings/app`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(patch)
      });
      if (!res.ok) throw new Error(`Patch app settings HTTP ${res.status}`);
      return res.json();
    },
    [baseUrl]
  );

  const getPiMcp = useCallback(async () => {
    const res = await fetch(`${baseUrl}/settings/pi/mcp`);
    if (!res.ok) throw new Error(`Pi MCP HTTP ${res.status}`);
    return res.json();
  }, [baseUrl]);

  const getPiSkills = useCallback(async () => {
    const res = await fetch(`${baseUrl}/settings/pi/skills`);
    if (!res.ok) throw new Error(`Pi skills HTTP ${res.status}`);
    return res.json();
  }, [baseUrl]);

  const getPiPlugins = useCallback(async () => {
    const res = await fetch(`${baseUrl}/settings/pi/plugins`);
    if (!res.ok) throw new Error(`Pi plugins HTTP ${res.status}`);
    return res.json();
  }, [baseUrl]);

  const getMemories = useCallback(async () => {
    const res = await fetch(`${baseUrl}/api/memory`);
    if (!res.ok) throw new Error(`Memory HTTP ${res.status}`);
    return res.json();
  }, [baseUrl]);

  const searchMemories = useCallback(
    async (q = '', category = '') => {
      const params = new URLSearchParams();
      if (q) params.set('q', q);
      if (category && category !== 'All') params.set('category', category);
      const res = await fetch(`${baseUrl}/api/memory/search?${params.toString()}`);
      if (!res.ok) throw new Error(`Memory search HTTP ${res.status}`);
      return res.json();
    },
    [baseUrl]
  );

  const saveMemory = useCallback(
    async ({ content, category = 'fact' }) => {
      const res = await fetch(`${baseUrl}/api/memory`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content, category, confidence: 0.9, importance: 0.7 })
      });
      if (!res.ok) throw new Error(`Save memory HTTP ${res.status}`);
      return res.json();
    },
    [baseUrl]
  );

  const deleteMemory = useCallback(
    async (memoryId) => {
      const res = await fetch(`${baseUrl}/api/memory/${encodeURIComponent(memoryId)}`, {
        method: 'DELETE'
      });
      if (!res.ok) throw new Error(`Delete memory HTTP ${res.status}`);
      return res.json();
    },
    [baseUrl]
  );

  const getPiModels = useCallback(
    async (refresh = false) => {
      const res = await fetch(`${baseUrl}/settings/pi/models${refresh ? '?refresh=true' : ''}`);
      if (!res.ok) throw new Error(`Pi models HTTP ${res.status}`);
      return res.json();
    },
    [baseUrl]
  );

  const getPiProviders = useCallback(async () => {
    const res = await fetch(`${baseUrl}/settings/pi/providers`);
    if (!res.ok) throw new Error(`Pi providers HTTP ${res.status}`);
    return res.json();
  }, [baseUrl]);

  const setPiDefaultModel = useCallback(
    async ({ provider, modelId }) => {
      const res = await fetch(`${baseUrl}/settings/pi/models/default`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ provider, model_id: modelId })
      });
      if (!res.ok) throw new Error(`Set default model HTTP ${res.status}`);
      return res.json();
    },
    [baseUrl]
  );

  const listSessions = useCallback(async () => {
    const res = await fetch(`${baseUrl}/sessions`);
    if (!res.ok) throw new Error(`List sessions HTTP ${res.status}`);
    return res.json();
  }, [baseUrl]);

  const createSession = useCallback(
    async (sessionId) => {
      const res = await fetch(`${baseUrl}/sessions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(sessionId ? { session_id: sessionId } : {})
      });
      if (!res.ok) {
        const err = await res.text().catch(() => '');
        throw new Error(`Create session HTTP ${res.status}${err ? `: ${err}` : ''}`);
      }
      return res.json();
    },
    [baseUrl]
  );

  const deleteSession = useCallback(
    async (sessionId) => {
      const res = await fetch(`${baseUrl}/sessions/${encodeURIComponent(sessionId)}`, {
        method: 'DELETE'
      });
      if (!res.ok && res.status !== 404) {
        throw new Error(`Delete session HTTP ${res.status}`);
      }
      return res.status === 404 ? { status: 'not_found', session_id: sessionId } : res.json();
    },
    [baseUrl]
  );

  const resumeSession = useCallback(
    async (sessionId) => {
      const res = await fetch(`${baseUrl}/sessions/${encodeURIComponent(sessionId)}/resume`, {
        method: 'POST'
      });
      if (!res.ok) {
        throw new Error(`Resume session HTTP ${res.status}`);
      }
      return res.json();
    },
    [baseUrl]
  );

  const sendPrompt = useCallback(
    async ({
      sessionId,
      prompt,
      attachments = [],
      agentId = null,
      model,
      effort,
      approvalMode,
      onThinkingDelta,
      onToolCall,
      onApprovalRequired,
      onTextDelta,
      onComplete,
      onError
    }) => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      try {
        const res = await fetch(`${baseUrl}/api/agent/run`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          signal: controller.signal,
          body: JSON.stringify({
            sessionId,
            prompt,
            attachments: attachments.map((a) => (typeof a === 'string' ? a : a?.id || a?.label)).filter(Boolean),
            agentId: agentId || undefined,
            model: model?.id,
            effort,
            approvalMode
          })
        });

        if (!res.ok || !res.body) {
          const errText = await res.text().catch(() => '');
          throw new Error(`Pi Agent HTTP ${res.status}${errText ? `: ${errText}` : ''}`);
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        let completed = false;

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });

          const lines = buffer.split('\n');
          buffer = lines.pop() || '';

          for (const line of lines) {
            const clean = line.replace(/^data:\s*/, '').trim();
            if (!clean || clean === '[DONE]') continue;

            const evt = JSON.parse(clean);
            if (evt.type === 'thinking_delta') onThinkingDelta?.(evt.text);
            else if (evt.type === 'tool_call') onToolCall?.(evt.tool);
            else if (evt.type === 'approval_required') onApprovalRequired?.(evt.approval || evt);
            else if (evt.type === 'text_delta') onTextDelta?.(evt.text);
            else if (evt.type === 'error') onError?.(new Error(evt.error || 'Pi runtime error'));
            else if (evt.type === 'done') {
              completed = true;
              onComplete?.({ aborted: Boolean(evt.aborted), usage: evt.usage });
            }
          }
        }

        if (!completed) {
          onComplete?.({ aborted: false, usage: null });
        }
      } catch (err) {
        if (err.name === 'AbortError') {
          onComplete?.({ aborted: true, usage: null });
        } else {
          onError?.(err);
        }
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
        }
      }
    },
    [baseUrl]
  );

  const abortRun = useCallback(
    async (sessionId) => {
      if (sessionId) {
        try {
          await fetch(`${baseUrl}/api/agent/abort`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ sessionId })
          });
        } catch {
          // Best effort; local AbortController still cancels the reader
        }
      }
      abortRef.current?.abort();
      abortRef.current = null;
    },
    [baseUrl]
  );

  const approveTool = useCallback(
    async ({ sessionId, requestId, approved }) => {
      const res = await fetch(`${baseUrl}/api/agent/approve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sessionId, approvalId: requestId, approved })
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Approval HTTP ${res.status}`);
      }
      return res.json();
    },
    [baseUrl]
  );

  return {
    approveTool,
    checkHealth,
    getSystemStatus,
    getAppSettings,
    patchAppSettings,
    getPiMcp,
    getPiSkills,
    getPiPlugins,
    getMemories,
    searchMemories,
    saveMemory,
    deleteMemory,
    getPiModels,
    getPiProviders,
    setPiDefaultModel,
    listSessions,
    createSession,
    deleteSession,
    resumeSession,
    sendPrompt,
    abortRun
  };
}
