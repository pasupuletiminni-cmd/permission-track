import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  Loader2,
  MailCheck,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import apiClient, { getErrorMessage } from '../api/client';

type VerifyOutcome = 'loading' | 'verified' | 'expired' | 'already_used' | 'invalid';

interface VerifyOutcomePayload {
  outcome: VerifyOutcome;
  message: string;
  portal: string;
}

// Deduplicates React 18 StrictMode double-mount verification calls for the same token
const inFlightVerifications = new Map<string, Promise<VerifyOutcomePayload>>();

export function runDeduplicatedVerification(token: string, email?: string | null): Promise<VerifyOutcomePayload> {
  const key = `${token.trim()}::${(email || '').trim().toLowerCase()}`;
  const existing = inFlightVerifications.get(key);
  if (existing) return existing;

  const req = apiClient
    .post('/auth/verify-email', {
      token: token.trim(),
      email: email?.trim() || undefined,
    })
    .then((res) => ({
      outcome: 'verified' as const,
      message: res.data?.message || 'Email verification successful. You may now log in.',
      portal: res.data?.portal || 'student',
    }))
    .catch((err) => {
      if (axios.isAxiosError(err) && err.response) {
        const code = err.response.data?.error_code;
        const detail = err.response.data?.detail || getErrorMessage(err, 'Invalid verification link.');
        if (code === 'TOKEN_EXPIRED' || err.response.status === 410) {
          return { outcome: 'expired' as const, message: detail, portal: 'student' };
        }
        if (code === 'TOKEN_ALREADY_USED') {
          return { outcome: 'already_used' as const, message: detail, portal: 'student' };
        }
        return { outcome: 'invalid' as const, message: detail, portal: 'student' };
      }
      return {
        outcome: 'invalid' as const,
        message: getErrorMessage(err, 'Unable to verify link right now.'),
        portal: 'student',
      };
    });

  inFlightVerifications.set(key, req);
  return req;
}

const VerifyEmailPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const token = (searchParams.get('token') || searchParams.get('verify_token') || '').trim();
  const emailParam = (searchParams.get('email') || '').trim();

  const [state, setState] = useState<VerifyOutcomePayload>(() =>
    token
      ? { outcome: 'loading', message: 'Verifying your email link...', portal: 'student' }
      : { outcome: 'invalid', message: 'Invalid verification link. No verification token was found in the URL.', portal: 'student' }
  );

  const [resendEmail, setResendEmail] = useState(emailParam);
  const [resendLoading, setResendLoading] = useState(false);
  const [resendSuccess, setResendSuccess] = useState<string | null>(null);
  const [resendError, setResendError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    let active = true;
    runDeduplicatedVerification(token, emailParam).then((res) => {
      if (active) setState(res);
    });
    return () => {
      active = false;
    };
  }, [token, emailParam]);

  const handleResend = async (e: React.FormEvent) => {
    e.preventDefault();
    setResendSuccess(null);
    setResendError(null);
    if (!resendEmail.trim()) {
      setResendError('Enter your registered email address.');
      return;
    }
    setResendLoading(true);
    try {
      const res = await apiClient.post('/auth/resend-verification', { email: resendEmail.trim() });
      setResendSuccess(res.data?.message || 'Verification email sent successfully.');
    } catch (err) {
      setResendError(getErrorMessage(err, 'Unable to send verification email.'));
    } finally {
      setResendLoading(false);
    }
  };

  return (
    <div className="min-h-screen sky-gradient-hero px-4 py-10 flex items-center justify-center">
      <div className="w-full max-w-lg rounded-3xl border border-sky-200 bg-white p-8 shadow-xl shadow-sky-100/70 space-y-6">
        <div className="flex items-center justify-between">
          <Link to="/" className="inline-flex items-center gap-2 text-xs font-semibold text-sky-700 hover:underline">
            <ArrowLeft className="h-4 w-4" /> Back to Home
          </Link>
          <div className="flex items-center gap-1.5 text-xs font-bold text-[#0F172A]">
            <ShieldCheck className="h-4 w-4 text-sky-600" /> Permission Track
          </div>
        </div>

        {state.outcome === 'loading' && (
          <div className="rounded-2xl border border-sky-100 bg-sky-50/60 p-6 text-center space-y-3">
            <Loader2 className="h-8 w-8 text-sky-600 animate-spin mx-auto" />
            <h1 className="font-display text-xl font-bold text-[#0F172A]">Verifying Your Email</h1>
            <p className="text-sm text-slate-600">{state.message}</p>
          </div>
        )}

        {state.outcome === 'verified' && (
          <div className="rounded-2xl border border-teal-200 bg-teal-50 p-6 text-center space-y-4">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[#0D9488] text-white">
              <CheckCircle2 className="h-6 w-6" />
            </div>
            <div>
              <h1 className="font-display text-xl font-extrabold text-[#0F172A]">Email Confirmed & Approved</h1>
              <p className="mt-1.5 text-sm text-teal-900">{state.message}</p>
            </div>
            <Link to={`/login/${state.portal}`} className="btn-teal w-full justify-center">
              <MailCheck className="h-4 w-4" /> Proceed to Sign In
            </Link>
          </div>
        )}

        {state.outcome === 'expired' && (
          <div className="rounded-2xl border border-amber-200 bg-amber-50 p-6 text-center space-y-3">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-500 text-white">
              <Clock className="h-6 w-6" />
            </div>
            <h1 className="font-display text-xl font-extrabold text-[#0F172A]">Verification Link Expired</h1>
            <p className="text-sm text-amber-900">{state.message}</p>
          </div>
        )}

        {state.outcome === 'already_used' && (
          <div className="rounded-2xl border border-sky-200 bg-sky-50 p-6 text-center space-y-3">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-sky-600 text-white">
              <ShieldAlert className="h-6 w-6" />
            </div>
            <h1 className="font-display text-xl font-extrabold text-[#0F172A]">Verification Link Already Used</h1>
            <p className="text-sm text-slate-700">{state.message}</p>
            <div className="pt-2">
              <Link to="/login/student" className="btn-primary w-full justify-center">
                Go to Student Login
              </Link>
            </div>
          </div>
        )}

        {state.outcome === 'invalid' && (
          <div className="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-center space-y-3">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-rose-600 text-white">
              <AlertCircle className="h-6 w-6" />
            </div>
            <h1 className="font-display text-xl font-extrabold text-[#0F172A]">Invalid Verification Link</h1>
            <p className="text-sm text-rose-900">{state.message}</p>
          </div>
        )}

        {state.outcome !== 'verified' && state.outcome !== 'loading' && (
          <form onSubmit={handleResend} className="space-y-3 border-t border-sky-100 pt-5">
            <div>
              <h2 className="text-sm font-bold text-[#0F172A]">Request a New Verification Link</h2>
              <p className="text-xs text-slate-500">
                Enter your registered college email address to invalidate old links and receive a fresh one.
              </p>
            </div>

            {resendSuccess && (
              <div className="rounded-xl border border-teal-200 bg-teal-50 p-3 text-xs font-semibold text-teal-900">
                {resendSuccess}
              </div>
            )}
            {resendError && (
              <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs font-medium text-rose-800">
                {resendError}
              </div>
            )}

            <div>
              <label htmlFor="resend-email" className="block text-xs font-semibold text-slate-700 mb-1">
                Registered Email Address
              </label>
              <input
                id="resend-email"
                type="email"
                required
                value={resendEmail}
                onChange={(e) => setResendEmail(e.target.value)}
                placeholder="student@campus.edu"
                className="input-light"
              />
            </div>

            <button type="submit" disabled={resendLoading} className="btn-primary w-full justify-center">
              <RefreshCw className={`h-4 w-4 ${resendLoading ? 'animate-spin' : ''}`} />
              {resendLoading ? 'Sending Email...' : 'Resend Verification Email'}
            </button>
          </form>
        )}
      </div>
    </div>
  );
};

export default VerifyEmailPage;
