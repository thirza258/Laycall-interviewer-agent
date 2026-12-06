import { useEffect, useRef, useState } from 'react';
import * as api from '../api';
import { Card, Empty, Notice, PageHeader, buttonClass, ghostButtonClass, inputClass } from './ui';

const SpeechRecognition = typeof window !== 'undefined'
  ? (window.SpeechRecognition || window.webkitSpeechRecognition)
  : null;

export default function VoicePractice() {
  const [session, setSession] = useState(null);
  const [prompt, setPrompt] = useState('Tell me about a technically difficult project you owned.');
  const [transcript, setTranscript] = useState([]);
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState('');
  const [manual, setManual] = useState('');
  const [consent, setConsent] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const recognition = useRef(null);
  const startedAt = useRef(null);

  useEffect(() => () => {
    recognition.current?.stop?.();
    if (typeof window !== 'undefined') window.speechSynthesis?.cancel();
  }, []);

  async function create() {
    setBusy(true);
    setError(null);
    try {
      const created = await api.createVoiceSession({});
      setSession(created);
      setTranscript([]);
      setFeedback(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function pushSegment(role, text) {
    if (!session || !text.trim()) return;
    try {
      await api.appendVoiceTranscript(session.id, {
        role,
        text: text.trim(),
        duration_seconds: startedAt.current ? Math.max(1, (Date.now() - startedAt.current) / 1000) : null,
      });
      setTranscript((current) => [...current, { role, text: text.trim() }]);
    } catch (err) {
      setError(err.message);
    }
  }

  function startListening() {
    if (!SpeechRecognition) {
      setError('This browser does not support speech recognition. Use the text fallback below.');
      return;
    }
    const speech = new SpeechRecognition();
    speech.continuous = true;
    speech.interimResults = true;
    speech.lang = 'en-US';
    speech.onresult = (event) => {
      let finalText = '';
      let interimText = '';
      for (let index = event.resultIndex; index < event.results.length; index += 1) {
        const result = event.results[index];
        if (result.isFinal) finalText += result[0].transcript;
        else interimText += result[0].transcript;
      }
      setInterim(interimText);
      if (finalText.trim()) pushSegment('candidate', finalText);
    };
    speech.onerror = (event) => {
      setError(`Speech recognition: ${event.error}`);
      setListening(false);
    };
    speech.onend = () => setListening(false);
    recognition.current = speech;
    startedAt.current = Date.now();
    speech.start();
    setListening(true);
  }

  function stopListening() {
    recognition.current?.stop();
    setListening(false);
  }

  async function analyze() {
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.analyzeVoiceSession(session.id);
      setFeedback(result.speech_feedback);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function updateConsent(value) {
    setConsent(value);
    if (session) {
      try {
        await api.setVoiceConsent(session.id, value);
      } catch (err) {
        setError(err.message);
      }
    }
  }

  return (
    <div>
      <PageHeader title="Voice interview practice" description="Speak your answers, review the transcript, and get pacing and filler-word coaching. Audio is never uploaded unless you explicitly allow it." />
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}

      {!session ? (
        <Card>
          <p className="text-sm text-[#c7c2e0]">Start a voice session to enable the microphone. Speech recognition runs on your device; only the transcript is sent to your account.</p>
          <button className={`${buttonClass} mt-4`} onClick={create} disabled={busy}>{busy ? 'Starting…' : 'Start voice session'}</button>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[1.2fr_1fr]">
          <div className="space-y-4">
            <Card>
              <h2 className="text-sm font-semibold uppercase tracking-wide text-[#9a96b5]">Interviewer prompt</h2>
              <textarea className={`${inputClass} mt-2`} rows={3} value={prompt} onChange={(event) => setPrompt(event.target.value)} />
              <div className="mt-2 flex flex-wrap gap-2">
                <button className={ghostButtonClass} onClick={() => { window.speechSynthesis.cancel(); window.speechSynthesis.speak(new SpeechSynthesisUtterance(prompt)); }}>
                  Speak prompt
                </button>
                <button className={ghostButtonClass} onClick={() => window.speechSynthesis.cancel()}>Stop audio</button>
              </div>
            </Card>

            <Card>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold uppercase tracking-wide text-[#9a96b5]">Your answer</h2>
                {SpeechRecognition ? (
                  listening
                    ? <button className={`${buttonClass} bg-red-600 hover:bg-red-500`} onClick={stopListening}>Stop recording</button>
                    : <button className={buttonClass} onClick={startListening}>Start speaking</button>
                ) : <span className="text-xs text-amber-300">Speech recognition unavailable — use the text fallback.</span>}
              </div>
              {interim && <p className="mt-3 rounded-lg bg-[#181832] p-3 text-sm italic text-[#9a96b5]">{interim}</p>}
              <div className="mt-3 flex gap-2">
                <input className={inputClass} placeholder="Type a transcript segment as fallback…" value={manual} onChange={(event) => setManual(event.target.value)} />
                <button className={ghostButtonClass} onClick={() => { pushSegment('candidate', manual); setManual(''); }}>Add</button>
              </div>
              <div className="mt-4 max-h-64 space-y-2 overflow-y-auto">
                {transcript.length === 0 ? <p className="text-sm text-[#8f89ad]">No transcript yet.</p> : transcript.map((segment, index) => (
                  <p key={index} className="rounded-lg bg-[#181832] p-3 text-sm text-[#c7c2e0]">{segment.text}</p>
                ))}
              </div>
            </Card>

            <Card>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <label className="flex items-center gap-2 text-sm text-[#c7c2e0]">
                  <input type="checkbox" checked={consent} onChange={(event) => updateConsent(event.target.checked)} />
                  Allow optional audio recording storage
                </label>
                <button className={buttonClass} onClick={analyze} disabled={busy || transcript.length === 0}>{busy ? 'Analyzing…' : 'Analyze delivery'}</button>
              </div>
              <p className="mt-2 text-xs text-[#7f7a9c]">Audio storage is off by default. You can delete recordings at any time; transcripts remain editable.</p>
            </Card>
          </div>

          <Card>
            <h2 className="mb-3 text-lg font-semibold text-white">Communication coaching</h2>
            {!feedback ? <Empty>Speak an answer, then analyze to see pacing and filler-word signals.</Empty> : (
              <div className="space-y-3">
                {[
                  ['Words', feedback.word_count],
                  ['Duration', `${feedback.duration_seconds}s`],
                  ['Pace', feedback.words_per_minute != null ? `${feedback.words_per_minute} wpm` : '—'],
                  ['Filler words', feedback.filler_count],
                  ['Filler rate', feedback.filler_rate_per_100_words != null ? `${feedback.filler_rate_per_100_words} per 100 words` : '—'],
                ].map(([label, value]) => (
                  <div key={label} className="flex justify-between rounded-lg bg-[#181832] px-3 py-2 text-sm">
                    <span className="text-[#9a96b5]">{label}</span><span className="font-semibold text-white">{value}</span>
                  </div>
                ))}
                <ul className="list-disc space-y-1 pl-5 text-sm text-[#c7c2e0]">{feedback.notes.map((note, index) => <li key={index}>{note}</li>)}</ul>
                <p className="rounded-lg bg-[#141c35] p-3 text-xs text-[#9a96b5]">{feedback.disclaimer}</p>
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}