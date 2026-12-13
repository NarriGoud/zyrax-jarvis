import React from 'react';
import { Loader2, Mic, Radio, Volume2, VolumeX } from 'lucide-react';
import { WaveformIcon } from '../../icons/CustomIcons.jsx';

export function JarvisVoiceOrb({
  voiceStage,
  liveTranscript,
  onStartVoice,
  onStopVoice,
  onInterruptTts,
  whisperModel,
  piperVoice,
  wakeWordEnabled,
  setWakeWordEnabled,
  autoSpeak,
  setAutoSpeak,
  darkMode
}) {
  const isListening = voiceStage === 'listening' || voiceStage === 'transcribing';
  const isThinking = voiceStage === 'thinking';
  const isSpeaking = voiceStage === 'speaking';

  const handleOrbClick = () => {
    if (isListening) onStopVoice();
    else if (isSpeaking) onInterruptTts();
    else if (!isThinking) onStartVoice();
  };

  return (
    <div className={`w-full rounded-2xl border p-4 sm:p-5 flex flex-col items-center text-center transition-all ${darkMode ? 'bg-[#171719] border-[#26262a]' : 'bg-white border-zinc-200 shadow-xs'}`}>
      <div className="flex flex-wrap items-center justify-center gap-2 mb-4">
        <span
          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-mono border ${
            isListening
              ? 'bg-sky-500/15 border-sky-500/35 text-sky-400'
              : isSpeaking
              ? 'bg-emerald-500/15 border-emerald-500/35 text-emerald-400'
              : isThinking
              ? 'bg-indigo-500/15 border-indigo-500/35 text-indigo-300'
              : darkMode
              ? 'bg-[#121214] border-[#28282e] text-zinc-400'
              : 'bg-zinc-100 border-zinc-200 text-zinc-600'
          }`}
        >
          <span
            className={`w-1.5 h-1.5 rounded-full ${
              isListening ? 'bg-sky-400 animate-ping' : isSpeaking ? 'bg-emerald-400 animate-pulse' : isThinking ? 'bg-indigo-400 animate-pulse' : 'bg-emerald-400'
            }`}
          />
          <span>
            {isListening ? 'WHISPER STT LISTENING' : isThinking ? 'PI AGENT RUNTIME' : isSpeaking ? 'PIPER TTS SPEAKING' : 'PIPECAT READY'}
          </span>
        </span>
      </div>

      <div className="relative flex items-center justify-center my-1">
        {(isListening || isSpeaking) && (
          <span className={`absolute w-24 h-24 rounded-full animate-ping opacity-25 ${isListening ? 'bg-sky-400' : 'bg-emerald-400'}`} />
        )}
        <button
          type="button"
          onClick={handleOrbClick}
          disabled={isThinking}
          aria-label="Jarvis Voice Trigger"
          className={`relative w-20 h-20 rounded-full flex items-center justify-center border-2 transition-all duration-200 active:scale-95 ${
            isListening
              ? 'bg-sky-500/20 border-sky-400 text-sky-300 shadow-[0_0_32px_rgba(56,189,248,0.35)]'
              : isSpeaking
              ? 'bg-emerald-500/20 border-emerald-400 text-emerald-300 shadow-[0_0_32px_rgba(52,211,153,0.35)]'
              : isThinking
              ? 'bg-indigo-500/20 border-indigo-400 text-indigo-300 cursor-wait'
              : darkMode
              ? 'bg-[#121214] border-[#32323a] hover:border-sky-400/70 text-zinc-200 hover:text-sky-300 shadow-lg'
              : 'bg-zinc-50 border-zinc-300 hover:border-sky-500 text-zinc-800 shadow-sm'
          }`}
        >
          {isListening ? (
            <WaveformIcon className="w-8 h-8 animate-pulse" />
          ) : isThinking ? (
            <Loader2 className="w-7 h-7 animate-spin" />
          ) : isSpeaking ? (
            <Volume2 className="w-7 h-7 animate-pulse" />
          ) : (
            <Mic className="w-7 h-7" />
          )}
        </button>
      </div>

      <div className="mt-3 min-h-[38px] flex flex-col items-center justify-center px-2">
        {liveTranscript ? (
          <p className="text-xs sm:text-sm font-medium text-sky-300 max-w-md">“{liveTranscript}”</p>
        ) : (
          <>
            <div className="text-xs sm:text-sm font-semibold">
              {isListening
                ? 'Listening... Tap orb or press Space to send'
                : isThinking
                ? 'Executing in Pi Coding Agent...'
                : isSpeaking
                ? 'Jarvis speaking... Tap orb to barge-in'
                : 'Tap to Speak or press Spacebar'}
            </div>
            <div className="text-[11px] font-mono mt-0.5 text-zinc-500">
              {whisperModel} · {piperVoice.replace('piper-', '')}
            </div>
          </>
        )}
      </div>

      <div className="mt-3 pt-3 border-t border-[#26262a] w-full flex flex-wrap items-center justify-center gap-2 text-[11px]">
        <button
          type="button"
          onClick={() => setWakeWordEnabled(!wakeWordEnabled)}
          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border transition-colors ${
            wakeWordEnabled
              ? 'bg-sky-500/10 border-sky-500/30 text-sky-400'
              : darkMode
              ? 'bg-[#121214] border-[#28282e] text-zinc-400'
              : 'bg-zinc-100 border-zinc-200 text-zinc-600'
          }`}
        >
          <Radio className="w-3 h-3" />
          <span>Wake Word: {wakeWordEnabled ? 'On' : 'Off'}</span>
        </button>

        <button
          type="button"
          onClick={() => setAutoSpeak(!autoSpeak)}
          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border transition-colors ${
            autoSpeak
              ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
              : darkMode
              ? 'bg-[#121214] border-[#28282e] text-zinc-400'
              : 'bg-zinc-100 border-zinc-200 text-zinc-600'
          }`}
        >
          {autoSpeak ? <Volume2 className="w-3 h-3" /> : <VolumeX className="w-3 h-3" />}
          <span>Piper TTS: {autoSpeak ? 'Auto' : 'Muted'}</span>
        </button>
      </div>
    </div>
  );
}
