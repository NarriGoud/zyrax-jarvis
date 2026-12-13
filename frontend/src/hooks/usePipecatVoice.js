import { useState, useRef, useCallback, useEffect } from 'react';

/**
 * Local Pipecat WebSocket / RTVI Audio Bridge
 * Captures 16kHz mono microphone audio, streams PCM frames to Pipecat (Whisper STT),
 * receives real-time transcripts, and plays back Piper TTS audio chunks with barge-in support.
 */
export function usePipecatVoice({
  wsUrl = 'ws://127.0.0.1:8765/ws',
  autoSpeak = true,
  onFinalTranscript
}) {
  const [voiceStage, setVoiceStage] = useState('idle'); // 'idle' | 'listening' | 'thinking' | 'speaking'
  const [liveTranscript, setLiveTranscript] = useState('');
  const [isConnected, setIsConnected] = useState(false);

  const wsRef = useRef(null);
  const mediaStreamRef = useRef(null);
  const audioCtxRef = useRef(null);
  const processorRef = useRef(null);
  const activeAudioRef = useRef(null);

  const stopAudioPlayback = useCallback(() => {
    if (activeAudioRef.current) {
      activeAudioRef.current.pause();
      activeAudioRef.current = null;
    }
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'barge_in' }));
    }
    setVoiceStage('idle');
  }, []);

  const playTtsAudio = useCallback(
    async (base64OrUrl) => {
      if (!autoSpeak) {
        setVoiceStage('idle');
        return;
      }
      stopAudioPlayback();
      setVoiceStage('speaking');
      const src = base64OrUrl.startsWith('http') || base64OrUrl.startsWith('data:')
        ? base64OrUrl
        : `data:audio/wav;base64,${base64OrUrl}`;

      const audio = new Audio(src);
      activeAudioRef.current = audio;
      audio.onended = () => {
        activeAudioRef.current = null;
        setVoiceStage('idle');
      };
      audio.onerror = () => {
        activeAudioRef.current = null;
        setVoiceStage('idle');
      };
      await audio.play().catch(() => setVoiceStage('idle'));
    },
    [autoSpeak, stopAudioPlayback]
  );

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return;
    try {
      const ws = new WebSocket(wsUrl);
      ws.onopen = () => setIsConnected(true);
      ws.onclose = () => {
        setIsConnected(false);
        setVoiceStage('idle');
      };
      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === 'stt_partial') {
            setLiveTranscript(msg.text || '');
          } else if (msg.type === 'stt_final') {
            setLiveTranscript('');
            setVoiceStage('thinking');
            onFinalTranscript?.(msg.text);
          } else if (msg.type === 'tts_audio') {
            playTtsAudio(msg.audio);
          }
        } catch {
          // Ignore binary frames if sent raw
        }
      };
      wsRef.current = ws;
    } catch {
      setIsConnected(false);
    }
  }, [wsUrl, onFinalTranscript, playTtsAudio]);

  const startListening = useCallback(async () => {
    connect();
    setLiveTranscript('');
    setVoiceStage('listening');

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { sampleRate: 16000, channelCount: 1, echoCancellation: true, noiseSuppression: true }
      });
      mediaStreamRef.current = stream;

      const audioCtx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 16000 });
      audioCtxRef.current = audioCtx;
      const source = audioCtx.createMediaStreamSource(stream);
      const processor = audioCtx.createScriptProcessor(4096, 1, 1);
      processorRef.current = processor;

      processor.onaudioprocess = (e) => {
        if (wsRef.current?.readyState !== WebSocket.OPEN) return;
        const float32 = e.inputBuffer.getChannelData(0);
        const int16 = new Int16Array(float32.length);
        for (let i = 0; i < float32.length; i++) {
          const s = Math.max(-1, Math.min(1, float32[i]));
          int16[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
        }
        wsRef.current.send(int16.buffer);
      };

      source.connect(processor);
      processor.connect(audioCtx.destination);
    } catch {
      setVoiceStage('idle');
    }
  }, [connect]);

  const stopListening = useCallback(() => {
    processorRef.current?.disconnect();
    audioCtxRef.current?.close();
    mediaStreamRef.current?.getTracks().forEach((t) => t.stop());

    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'end_utterance' }));
    }
    setVoiceStage('thinking');
  }, []);

  useEffect(() => {
    return () => {
      processorRef.current?.disconnect();
      audioCtxRef.current?.close();
      mediaStreamRef.current?.getTracks().forEach((t) => t.stop());
      wsRef.current?.close();
    };
  }, []);

  return {
    voiceStage,
    setVoiceStage,
    liveTranscript,
    setLiveTranscript,
    isConnected,
    startListening,
    stopListening,
    interruptTts: stopAudioPlayback,
    speakText: (text) => {
      if (wsRef.current?.readyState === WebSocket.OPEN && autoSpeak) {
        wsRef.current.send(JSON.stringify({ type: 'tts_speak', text }));
      }
    }
  };
}
