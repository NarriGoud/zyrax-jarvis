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

export const INITIAL_CONTEXT_PILLS = [];

export const INITIAL_SESSIONS = [];

export const INITIAL_TERMINAL_LOGS = [];
