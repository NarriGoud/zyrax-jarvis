import React from 'react';
import { Mic, Radio, Square, Volume2, VolumeX } from 'lucide-react';
import { WaveformIcon } from '../../icons/CustomIcons.jsx';

export function ActiveVoicePipelineBar({
  voiceStage,
  liveTranscript,
  onStartVoice,
  onStopVoice,
  onInterruptTts,
  autoSpeak,
  setAutoSpeak,
  wakeWordEnabled,
  setWakeWordEnabled,
  darkMode
}) {
  const isListening = voiceStage === 'listening' || voiceStage === 'transcribing';
  const isSpeaking = voiceStage === 'speaking';
  const isThinking = voiceStage === 'thinking';

  return (
    <div
      className={`mb-2 px-3 py-2 rounded-xl border flex items-center justify-between gap-2 text-xs ${
        darkMode ? 'bg-[#171719] border-[#26262a] text-zinc-300' : 'bg-white border-zinc-200 text-zinc-700 shadow-xs'
      }`}
    >
      <div className="flex items-center gap-2 min-w-0 flex-1">
        {isListening ? (
          <button
            type="button"
            onClick={onStopVoice}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-sky-500 text-zinc-950 font-semibold shrink-0"
          >
            <WaveformIcon className="w-3.5 h-3.5 animate-pulse" />
            <span>Send</span>
          </button>
        ) : isSpeaking ? (
          <button
            type="button"
            onClick={onInterruptTts}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-emerald-500 text-zinc-950 font-semibold shrink-0"
          >
            <Square className="w-3 h-3 fill-current" />
            <span>Barge In</span>
          </button>
        ) : (
          <button
            type="button"
            onClick={onStartVoice}
            disabled={isThinking}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg font-medium shrink-0 transition-colors ${
              darkMode
                ? 'bg-[#222227] hover:bg-[#2c2c33] text-sky-400 border border-[#303038]'
                : 'bg-zinc-100 hover:bg-zinc-200 text-sky-700'
            }`}
          >
            <Mic className="w-3.5 h-3.5" />
            <span>Speak</span>
          </button>
        )}

        <span className={`truncate text-[11px] ${darkMode ? 'text-zinc-400' : 'text-zinc-500'}`}>
          {liveTranscript
            ? `“${liveTranscript}”`
            : isThinking
            ? 'Pi Runtime executing...'
            : isSpeaking
            ? 'Piper TTS speaking...'
            : 'Whisper + Piper ready'}
        </span>
      </div>

      <div className="flex items-center gap-1 shrink-0">
        <button
          type="button"
          onClick={() => setWakeWordEnabled(!wakeWordEnabled)}
          title="Toggle Wake Word"
          className={`p-1.5 rounded-lg transition-colors ${
            wakeWordEnabled
              ? 'text-sky-400 bg-sky-500/10'
              : darkMode
              ? 'text-zinc-500 hover:text-zinc-300'
              : 'text-zinc-400 hover:text-zinc-700'
          }`}
        >
          <Radio className="w-3.5 h-3.5" />
        </button>
        <button
          type="button"
          onClick={() => setAutoSpeak(!autoSpeak)}
          title="Toggle Piper TTS Auto-Speak"
          className={`p-1.5 rounded-lg transition-colors ${
            autoSpeak
              ? 'text-emerald-400 bg-emerald-500/10'
              : darkMode
              ? 'text-zinc-500 hover:text-zinc-300'
              : 'text-zinc-400 hover:text-zinc-700'
          }`}
        >
          {autoSpeak ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
        </button>
      </div>
    </div>
  );
}
