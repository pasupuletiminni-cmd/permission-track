import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertTriangle, ArrowRight, Bot, CalendarCheck, ShieldAlert, Sparkles } from 'lucide-react';
import apiClient, { getErrorMessage, isAiNotConfiguredError } from '../api/client';

const AIAssistant: React.FC = () => {
  const navigate = useNavigate();
  const [prompt, setPrompt] = useState(
    'I need access to the AI laboratory tomorrow from 2 PM to 5 PM for a college hackathon project.'
  );
  const [smartResult, setSmartResult] = useState<Record<string, any> | null>(null);
  const [advice, setAdvice] = useState<Record<string, any> | null>(null);
  const [loading, setLoading] = useState(false);
  const [configError, setConfigError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .post('/ai/attendance-advice', {})
      .then((res) => setAdvice(res.data))
      .catch(() => {});
  }, []);

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setConfigError(null);
    setSmartResult(null);
    try {
      const res = await apiClient.post('/ai/smart-fill', { prompt });
      setSmartResult(res.data);
    } catch (err) {
      if (isAiNotConfiguredError(err)) {
        setConfigError(
          'Live AI API key is missing. Configure GEMINI_API_KEY or GROQ_API_KEY in backend/.env to run AGENTIX LLM Smart-Fill.'
        );
      } else {
        setError(getErrorMessage(err, 'Unable to analyze request.'));
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="font-display text-2xl font-extrabold text-[#0F172A]">
          AGENTIX — Intelligent Permission Assistant
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Powered by configured Gemini or Groq LLM APIs with Pydantic schema validation.
        </p>
      </div>

      <div className="flex items-start gap-3 rounded-2xl border border-sky-200 bg-sky-50 p-4 text-xs text-sky-900">
        <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-sky-600" />
        <div>
          <p className="font-bold">Human-in-the-Loop AI Policy</p>
          <p className="mt-0.5 text-slate-700 leading-relaxed">
            AGENTIX assists with structuring requests and consistency signals. It never auto-approves,
            never auto-rejects, never modifies attendance, and clearly notifies you when an LLM API key is unconfigured.
          </p>
        </div>
      </div>

      <div className="glass-card p-6 space-y-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-sky-600 text-white">
            <Bot className="h-5 w-5" />
          </div>
          <h2 className="font-display text-lg font-bold text-[#0F172A]">
            Smart-Fill Request Composer
          </h2>
        </div>

        <form onSubmit={handleAnalyze} className="space-y-3">
          <textarea
            rows={3}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Describe what permission you need, where, when, and why..."
            className="input-light"
          />
          {configError && (
            <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs font-medium text-amber-900">
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 mt-0.5" />
              <span>{configError}</span>
            </div>
          )}
          {error && <p className="text-xs font-medium text-rose-700">{error}</p>}
          <button type="submit" disabled={loading} className="btn-primary">
            <Sparkles className="h-4 w-4" />
            {loading ? 'Calling LLM API...' : 'Extract Structured Fields'}
          </button>
        </form>

        {smartResult && (
          <div className="mt-4 rounded-2xl border border-sky-200 bg-sky-50/70 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-sky-800">
                Extracted Permission Fields
              </span>
              <span className="rounded-full bg-white px-3 py-1 text-[11px] font-semibold text-sky-700 border border-sky-200">
                {smartResult.provider} ({smartResult.mode})
              </span>
            </div>

            <div className="grid gap-3 sm:grid-cols-2 text-xs">
              <div className="rounded-xl bg-white p-3 border border-sky-100">
                <span className="text-slate-500">Category</span>
                <p className="mt-0.5 font-bold text-[#0F172A]">{smartResult.category}</p>
              </div>
              <div className="rounded-xl bg-white p-3 border border-sky-100">
                <span className="text-slate-500">Venue</span>
                <p className="mt-0.5 font-bold text-[#0F172A]">{smartResult.venue}</p>
              </div>
              <div className="rounded-xl bg-white p-3 border border-sky-100">
                <span className="text-slate-500">Date & Time</span>
                <p className="mt-0.5 font-bold text-[#0F172A]">
                  {smartResult.date} · {smartResult.start_time} – {smartResult.end_time}
                </p>
              </div>
              <div className="rounded-xl bg-white p-3 border border-sky-100">
                <span className="text-slate-500">Short Reason</span>
                <p className="mt-0.5 font-bold text-[#0F172A]">{smartResult.short_reason}</p>
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => navigate('/student/apply', { state: smartResult })}
                className="btn-teal"
              >
                Use in Application Form
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}
      </div>

      {advice && (
        <div className="glass-card p-6">
          <div className="flex items-center gap-2 text-sm font-bold text-[#0F172A]">
            <CalendarCheck className="h-4 w-4 text-[#0D9488]" />
            <span>Attendance Eligibility Briefing</span>
          </div>
          <p className="mt-2 text-sm text-slate-700 leading-relaxed">{advice.advice}</p>
        </div>
      )}
    </div>
  );
};

export default AIAssistant;
