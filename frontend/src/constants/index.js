import { Cpu } from 'lucide-react';
import { AnthropicIcon, OpenAIIcon } from '../icons/CustomIcons.jsx';

export const MODEL_OPTIONS = [
  { id: 'claude-sonnet-5-5', name: 'Claude Sonnet 5.5', provider: 'Anthropic', context: '200k', icon: AnthropicIcon },
  { id: 'claude-opus-4-6', name: 'Claude Opus 4.6', provider: 'Anthropic', context: '200k', icon: AnthropicIcon },
  { id: 'gpt-6-1-sol', name: 'GPT-6.1 Sol', provider: 'OpenAI', context: '256k', icon: OpenAIIcon },
  { id: 'qwen-2-5-coder-local', name: 'Qwen 2.5 Coder 32B', provider: 'Ollama (Local)', context: '128k', icon: Cpu }
];

export const EFFORT_OPTIONS = ['Low', 'Medium', 'High'];

export const APPROVAL_OPTIONS = [
  { id: 'ask', label: 'Ask every time', shortLabel: 'Ask', description: 'Approve each tool call', risky: false },
  { id: 'edits', label: 'Allow edits', shortLabel: 'Allow edits', description: 'Edit files without asking', risky: false },
  { id: 'full', label: 'Full access', shortLabel: 'Full access', description: 'Run anything without asking', risky: true }
];

export const COMPOSER_MENTIONS = [
  { value: 'src/app/layout.tsx', label: 'layout.tsx', description: 'src/app', kind: 'file' },
  { value: 'src/lib/auth.ts', label: 'auth.ts', description: 'src/lib', kind: 'file' },
  { value: 'middleware.ts', label: 'middleware.ts', description: 'root', kind: 'file' },
  { value: 'src/app/dashboard/page.tsx', label: 'page.tsx', description: 'src/app/dashboard', kind: 'file' }
];

export const COMPOSER_COMMANDS = [
  { value: 'explain', label: 'explain', description: 'Explain the selected file or logic' },
  { value: 'test', label: 'test', description: 'Run unit & integration tests in terminal' },
  { value: 'browse', label: 'browse', description: 'Inspect local route in Browser Preview' },
  { value: 'audit', label: 'audit', description: 'Audit session tokens and middleware rules' }
];

export const INITIAL_CONTEXT_PILLS = [
  { id: 'ctx-1', label: 'src/app/layout.tsx', kind: 'file' },
  { id: 'ctx-2', label: 'Lines 12–40 of auth.ts', kind: 'snippet' },
  { id: 'ctx-3', label: 'nextjs.org/docs/app/ro...', kind: 'url' }
];

export const INITIAL_SESSIONS = [
  {
    id: 'sess-1',
    title: 'App Router Auth & Dashboard Verification',
    updatedAt: '2m ago',
    previewMode: 'browser',
    url: 'http://localhost:3000/dashboard',
    messages: [
      {
        id: 'm-101',
        role: 'user',
        viaVoice: true,
        timestamp: '15:12',
        contextPills: ['src/app/layout.tsx', 'Lines 12–40 of auth.ts'],
        content: 'Verify session rotation in auth.ts and check if /dashboard hydrates without SSR flicker.'
      },
      {
        id: 'm-102',
        role: 'assistant',
        timestamp: '15:12',
        thoughtDuration: '4 s',
        thoughts: [
          'Inspecting Lines 12–40 of src/lib/auth.ts for HttpOnly cookie rotation.',
          'Verifying server layout hydration boundary in src/app/layout.tsx.',
          'Running targeted auth unit tests and checking /dashboard response headers.'
        ],
        toolCalls: [
          {
            id: 'tc-1',
            type: 'browser',
            name: 'browser.navigate',
            title: 'http://localhost:3000/dashboard',
            status: 'completed',
            duration: '0.38s',
            summary: '200 OK • Authenticated layout & SaaS metrics hydrated'
          },
          {
            id: 'tc-2',
            type: 'terminal',
            name: 'terminal.exec',
            title: 'npm test -- src/lib/auth.test.ts',
            status: 'completed',
            duration: '1.12s',
            summary: 'PASS src/lib/auth.test.ts (6/6 assertions passed)'
          }
        ],
        content: `I have verified the authentication boundary in \`auth.ts\` and confirmed that \`src/app/layout.tsx\` hydrates cleanly on \`/dashboard\`.

### Verification Summary
- **Session Rotation (Lines 12–40 of auth.ts)**: Short-lived access tokens refresh seamlessly via \`HttpOnly\` cookies without triggering client layout flicker.
- **Dashboard Preview**: Active metrics (**$142,890 MRR**, **4,120 Active Orgs**, **99.99% Uptime**) are live in the **Browser Preview** pane on the right.

\`\`\`tsx
export async function verifySession(cookieStore) {
  const token = cookieStore.get('__omni_session')?.value;
  if (!token) return null;
  return await decodeAndRefreshToken(token, { graceSeconds: 30 });
}
\`\`\``,
        costBreakdown: { inputTokens: '2,840', outputTokens: '612', totalCost: '$0.0177' }
      }
    ]
  },
  {
    id: 'sess-2',
    title: 'Pipecat Whisper + Piper Latency Tuning',
    updatedAt: '1h ago',
    previewMode: 'terminal',
    url: 'http://localhost:3000/dashboard',
    messages: [
      {
        id: 'm-201',
        role: 'user',
        viaVoice: false,
        timestamp: '14:05',
        contextPills: [],
        content: 'Check local Whisper STT and Piper TTS pipeline latency.'
      },
      {
        id: 'm-202',
        role: 'assistant',
        timestamp: '14:05',
        thoughtDuration: '2 s',
        thoughts: ['Querying local Pipecat WebSocket frame timings and CUDA FP16 inference stats.'],
        toolCalls: [
          {
            id: 'tc-201',
            type: 'terminal',
            name: 'terminal.exec',
            title: 'pipecat-cli health --verbose',
            status: 'completed',
            duration: '0.45s',
            summary: 'Whisper STT: 42ms | Piper TTS: 19ms | Total RTT: 68ms'
          }
        ],
        content: 'Local Pipecat voice pipeline is healthy with **68 ms** end-to-end audio turnaround on CUDA FP16.',
        costBreakdown: { inputTokens: '920', outputTokens: '140', totalCost: '$0.0041' }
      }
    ]
  }
];

export const INITIAL_TERMINAL_LOGS = [
  { type: 'system', text: 'Pi Coding Agent Runtime v0.9.4 — Local Sandbox Ready' },
  { type: 'info', text: 'Pipecat Bridge: ws://127.0.0.1:8765 (Whisper STT + Piper TTS)' },
  { type: 'command', text: '$ npm test -- src/lib/auth.test.ts' },
  { type: 'success', text: 'PASS  src/lib/auth.test.ts (6 passed, 6 total) — 1.12s' }
];
