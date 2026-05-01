import { useState, useCallback, useRef, useEffect } from 'react';

interface VoiceModeProps {
  onSend: (text: string) => void;
  lastResponse: string | null;
  isProcessing: boolean;
}

type VoiceState = 'idle' | 'listening' | 'processing' | 'speaking';

export function VoiceMode({ onSend }: VoiceModeProps) {
  const [open, setOpen] = useState(false);
  const [state, setState] = useState<VoiceState>('idle');
  const [transcript, setTranscript] = useState('');
  const [, setResponseText] = useState('');
  const [currentSentence, setCurrentSentence] = useState('');
  const recognitionRef = useRef<any>(null);
  const audioQueueRef = useRef<Array<{ audio: string; text: string }>>([]);
  const playingRef = useRef(false);
  const abortRef = useRef<AbortController | null>(null);

  // Play queued audio chunks back-to-back
  const playNext = useCallback(() => {
    if (audioQueueRef.current.length === 0) {
      playingRef.current = false;
      setState('idle');
      // Auto-listen after done speaking
      setTimeout(() => {
        if (open) startListening();
      }, 400);
      return;
    }

    playingRef.current = true;
    const chunk = audioQueueRef.current.shift()!;
    setCurrentSentence(chunk.text);

    // Decode base64 audio
    const binary = atob(chunk.audio);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    const blob = new Blob([bytes], { type: 'audio/wav' });
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);

    audio.onended = () => {
      URL.revokeObjectURL(url);
      playNext(); // Play next chunk immediately
    };
    audio.onerror = () => {
      URL.revokeObjectURL(url);
      playNext();
    };
    audio.play().catch(() => playNext());
  }, [open]); // eslint-disable-line

  // Stream voice chat — sentence-by-sentence audio
  const sendVoice = useCallback(async (text: string) => {
    setState('processing');
    setResponseText('');
    setCurrentSentence('');
    audioQueueRef.current = [];

    // Also send to text chat for history
    onSend(text);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const res = await fetch('/api/voice/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text }),
        signal: controller.signal,
      });

      const reader = res.body!.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          try {
            const data = JSON.parse(line.slice(6));

            if (data.type === 'audio') {
              // Queue audio chunk
              audioQueueRef.current.push({ audio: data.audio, text: data.text });

              // Start playing as soon as first chunk arrives
              if (!playingRef.current) {
                setState('speaking');
                playNext();
              }
            } else if (data.type === 'text') {
              setResponseText(data.content || '');
            } else if (data.type === 'done') {
              // All chunks sent
            }
          } catch { /* skip */ }
        }
      }
    } catch (e) {
      if ((e as any)?.name !== 'AbortError') {
        console.error('Voice chat error:', e);
      }
      setState('idle');
    }
  }, [onSend, playNext]);

  // ── Whisper-based speech recognition ──────────────────────────────────────
  // Records audio via MediaRecorder, sends to local Whisper server for transcription.
  // Falls back to Web Speech API if Whisper is unavailable.

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const silenceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const WHISPER_URL = '/api/voice/transcribe'; // proxy to whisper server

  const startListening = useCallback(async () => {
    setState('listening');
    setTranscript('');
    setCurrentSentence('');
    chunksRef.current = [];

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      streamRef.current = stream;

      // Set up audio analysis for silence detection
      // CRITICAL: AudioContext must be explicitly resumed if suspended (browser autoplay policy)
      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      const audioCtx = new AudioCtx();
      if (audioCtx.state === 'suspended') {
        await audioCtx.resume();
      }
      const source = audioCtx.createMediaStreamSource(stream);
      const analyser = audioCtx.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.4;
      source.connect(analyser);
      analyserRef.current = analyser;

      // Pick a supported mime type
      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : MediaRecorder.isTypeSupported('audio/webm')
        ? 'audio/webm'
        : MediaRecorder.isTypeSupported('audio/mp4')
        ? 'audio/mp4'
        : '';

      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };

      recorder.onstop = async () => {
        // Stop stream tracks
        stream.getTracks().forEach((t) => t.stop());
        // Close audio context to free resources
        try { audioCtx.close(); } catch {}

        const blob = new Blob(chunksRef.current, { type: mimeType || 'audio/webm' });
        if (blob.size < 2000) {
          // Too little audio — likely no speech captured
          setTranscript('');
          setState('idle');
          return;
        }

        setState('processing');
        setTranscript('Transcribing...');

        // Send to Whisper
        const formData = new FormData();
        formData.append('file', blob, 'audio.webm');

        try {
          const res = await fetch(WHISPER_URL, { method: 'POST', body: formData });
          if (res.ok) {
            const data = await res.json();
            const text = (data.text || '').trim();
            if (text && text.length > 1) {
              setTranscript(text);
              sendVoice(text);
            } else {
              setTranscript('');
              setState('idle');
            }
          } else {
            console.error('Whisper transcribe failed:', res.status);
            setTranscript('');
            setState('idle');
          }
        } catch (err) {
          console.error('Transcribe error:', err);
          setState('idle');
        }
      };

      recorder.start(250); // collect in 250ms chunks

      // Adaptive silence detection
      // - Calibrate noise floor for first 500ms
      // - Need to hear speech BEFORE we start counting silence (don't stop during 2s grace period)
      let calibrationSamples: number[] = [];
      let noiseFloor = 0;
      let calibrated = false;
      let hasHeardSpeech = false;
      const startTime = Date.now();

      const checkSilence = () => {
        if (!analyserRef.current || !mediaRecorderRef.current || mediaRecorderRef.current.state !== 'recording') return;

        const data = new Uint8Array(analyserRef.current.frequencyBinCount);
        analyserRef.current.getByteFrequencyData(data);
        const avg = data.reduce((a, b) => a + b, 0) / data.length;
        const elapsed = Date.now() - startTime;

        // Calibration phase: first 500ms — measure noise floor
        if (elapsed < 500) {
          calibrationSamples.push(avg);
          requestAnimationFrame(checkSilence);
          return;
        }

        if (!calibrated) {
          // Noise floor = max sample during calibration + 6 (with min threshold of 12)
          noiseFloor = Math.max(12, Math.max(...calibrationSamples) + 6);
          calibrated = true;
        }

        // Sound detected if above noise floor
        const isSpeech = avg > noiseFloor;

        if (isSpeech) {
          hasHeardSpeech = true;
          // Cancel any pending stop
          if (silenceTimerRef.current) {
            clearTimeout(silenceTimerRef.current);
            silenceTimerRef.current = null;
          }
        } else if (hasHeardSpeech) {
          // Only count silence after we've heard real speech
          if (!silenceTimerRef.current) {
            silenceTimerRef.current = setTimeout(() => {
              if (mediaRecorderRef.current?.state === 'recording') {
                mediaRecorderRef.current.stop();
              }
            }, 1500); // 1.5s of silence → stop
          }
        } else if (elapsed > 10000) {
          // Hard timeout: 10s without any speech → give up
          if (mediaRecorderRef.current?.state === 'recording') {
            mediaRecorderRef.current.stop();
          }
          return;
        }

        requestAnimationFrame(checkSilence);
      };
      checkSilence();

    } catch (err) {
      console.error('Mic access failed:', err);
      setState('idle');
    }
  }, [sendVoice]);

  function handleOpen() {
    setOpen(true);
    // Start listening immediately — keep in same gesture chain so AudioContext can resume
    // (small delay to let the modal mount first)
    requestAnimationFrame(() => {
      requestAnimationFrame(() => startListening());
    });
  }

  function handleClose() {
    setOpen(false);
    setState('idle');
    setTranscript('');
    setResponseText('');
    setCurrentSentence('');
    audioQueueRef.current = [];
    playingRef.current = false;
    try { recognitionRef.current?.stop(); } catch {}
    try { abortRef.current?.abort(); } catch {}
  }

  function handleTap() {
    if (state === 'idle') {
      startListening();
    } else if (state === 'listening') {
      try { recognitionRef.current?.stop(); } catch {}
      setState('idle');
    } else if (state === 'speaking') {
      // Interrupt — stop audio, start listening
      audioQueueRef.current = [];
      playingRef.current = false;
      // Stop all audio elements
      document.querySelectorAll('audio').forEach((a) => { try { a.pause(); } catch {} });
      setState('idle');
      setTimeout(() => startListening(), 200);
    }
  }

  // Escape key closes
  useEffect(() => {
    if (!open) return;
    const handler = (e: KeyboardEvent) => { if (e.key === 'Escape') handleClose(); };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [open]); // eslint-disable-line

  // Floating button
  if (!open) {
    return (
      <button
        onClick={handleOpen}
        className="fixed bottom-24 right-6 w-12 h-12 rounded-full bg-emerald-600 hover:bg-emerald-700 text-white shadow-lg shadow-emerald-600/25 flex items-center justify-center transition-all hover:scale-105 z-50"
        title="Voice mode"
      >
        <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M12 18.75a6 6 0 006-6v-1.5m-6 7.5a6 6 0 01-6-6v-1.5m6 7.5v3.75m-3.75 0h7.5M12 15.75a3 3 0 01-3-3V4.5a3 3 0 116 0v8.25a3 3 0 01-3 3z" />
        </svg>
      </button>
    );
  }

  // Orb colors per state
  const orbStyle = {
    idle: 'bg-gray-800 ring-gray-600',
    listening: 'bg-emerald-600 ring-emerald-400 shadow-emerald-500/30 shadow-2xl',
    processing: 'bg-blue-600 ring-blue-400 shadow-blue-500/30 shadow-2xl',
    speaking: 'bg-purple-600 ring-purple-400 shadow-purple-500/30 shadow-2xl',
  }[state];

  const labelColor = {
    idle: 'text-gray-500',
    listening: 'text-emerald-400',
    processing: 'text-blue-400',
    speaking: 'text-purple-400',
  }[state];

  const label = {
    idle: 'Tap to speak',
    listening: 'Listening...',
    processing: 'Thinking...',
    speaking: currentSentence ? '' : 'Speaking...',
  }[state];

  return (
    <div className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-[#0a0a0a] select-none">
      {/* Close */}
      <button onClick={handleClose} className="absolute top-5 right-5 p-2 text-gray-600 hover:text-white transition-colors">
        <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
        </svg>
      </button>

      {/* Brand */}
      <div className="absolute top-5 left-6 flex items-center gap-2">
        <div className="w-6 h-6 rounded-full bg-emerald-600/20 flex items-center justify-center">
          <svg className="w-3.5 h-3.5 text-emerald-500" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M3 6c3 0 5 2 5 6s2 6 5 6 5-2 5-6-2-6-5-6" />
          </svg>
        </div>
        <span className="text-sm text-gray-600 font-medium">helix voice</span>
      </div>

      {/* Display text */}
      <div className="max-w-md text-center px-8 mb-16 min-h-[80px] flex items-center justify-center">
        {state === 'listening' && transcript && (
          <p className="text-2xl text-white font-light leading-relaxed">{transcript}</p>
        )}
        {state === 'processing' && (
          <p className="text-lg text-gray-500 font-light">{transcript || 'Processing...'}</p>
        )}
        {state === 'speaking' && currentSentence && (
          <p className="text-lg text-gray-300 font-light leading-relaxed">{currentSentence}</p>
        )}
        {state === 'idle' && (
          <p className="text-gray-700 text-base">Ask about drugs, interactions, or patient care</p>
        )}
      </div>

      {/* Orb */}
      <button
        onClick={handleTap}
        className={`relative w-32 h-32 rounded-full ${orbStyle} flex items-center justify-center transition-all duration-500 ring-4 ring-offset-4 ring-offset-[#0a0a0a] active:scale-90`}
      >
        {state === 'listening' && (
          <>
            <div className="absolute inset-0 rounded-full bg-emerald-500/20 animate-ping" style={{ animationDuration: '1.5s' }} />
            <div className="absolute inset-[-8px] rounded-full bg-emerald-500/10 animate-ping" style={{ animationDuration: '2s' }} />
          </>
        )}
        {state === 'speaking' && (
          <div className="flex items-end gap-[4px] h-10">
            {[...Array(5)].map((_, i) => (
              <div
                key={i}
                className="w-1.5 rounded-full bg-purple-300 animate-pulse"
                style={{
                  height: `${16 + Math.random() * 20}px`,
                  animationDelay: `${i * 120}ms`,
                  animationDuration: '400ms',
                }}
              />
            ))}
          </div>
        )}
        {state === 'processing' && (
          <div className="w-8 h-8 border-2 border-blue-300 border-t-transparent rounded-full animate-spin" />
        )}
        {state === 'idle' && (
          <svg className="w-8 h-8 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 18.75a6 6 0 006-6v-1.5m-6 7.5a6 6 0 01-6-6v-1.5m6 7.5v3.75m-3.75 0h7.5M12 15.75a3 3 0 01-3-3V4.5a3 3 0 116 0v8.25a3 3 0 01-3 3z" />
          </svg>
        )}
      </button>

      {/* Label */}
      <p className={`mt-8 text-sm font-medium ${labelColor} transition-colors`}>{label}</p>

      {/* Bottom hint */}
      <p className="absolute bottom-6 text-xs text-gray-800">
        {state === 'speaking' ? 'Tap to interrupt' : state === 'listening' ? 'Speak naturally' : 'Esc to close'}
      </p>
    </div>
  );
}
