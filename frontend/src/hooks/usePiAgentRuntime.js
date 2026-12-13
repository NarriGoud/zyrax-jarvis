import { useRef, useCallback } from 'react';

/**
 * Pi Coding Agent Runtime Streaming Client
 * Streams SSE / JSONL events (thinking_delta, tool_call, approval_required, text_delta, done)
 * from your local Pi Coding Agent server into the conversation state.
 */
export function usePiAgentRuntime({ baseUrl = 'http://127.0.0.1:8787' } = {}) {
  const abortRef = useRef(null);

  const sendPrompt = useCallback(
    async ({
      sessionId,
      prompt,
      attachments = [],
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
            attachments: attachments.map((a) => a.label),
            model: model.id,
            effort,
            approvalMode
          })
        });

        if (!res.ok || !res.body) {
          throw new Error(`Pi Agent HTTP ${res.status}`);
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';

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
            else if (evt.type === 'approval_required') onApprovalRequired?.(evt.approval);
            else if (evt.type === 'text_delta') onTextDelta?.(evt.text);
            else if (evt.type === 'done') onComplete?.(evt.usage);
          }
        }
      } catch (err) {
        if (err.name !== 'AbortError') {
          onError?.(err);
        }
      }
    },
    [baseUrl]
  );

  const resolveApproval = useCallback(
    async ({ sessionId, approvalId, approved }) => {
      await fetch(`${baseUrl}/api/agent/approve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sessionId, approvalId, approved })
      });
    },
    [baseUrl]
  );

  const abort = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
  }, []);

  return { sendPrompt, resolveApproval, abort };
}
