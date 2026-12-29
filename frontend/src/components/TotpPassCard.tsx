import React, { useCallback, useEffect, useState } from 'react';
import { QRCodeSVG } from 'qrcode.react';
import { CheckCircle2, Download, KeyRound, Lock, QrCode, RefreshCw, ShieldCheck, XCircle } from 'lucide-react';
import apiClient from '../api/client';

interface PassData {
  pass_id: string;
  qr_reference?: string;
  app_id: string;
  student_name: string;
  registration_number: string;
  department: string;
  category: string;
  venue: string;
  date: string;
  time_slot: string;
  request_status: string;
  code: string;
  remaining_seconds: number;
  period: number;
  algorithm: string;
  qr_token: string;
  qr_image_data_url?: string;
  qr_expires_at: number;
  one_time_use: boolean;
  used: boolean;
  status: string;
  expiry: string;
  security_note: string;
}

interface TotpPassCardProps {
  appId: string;
}

const TotpPassCard: React.FC<TotpPassCardProps> = ({ appId }) => {
  const [passData, setPassData] = useState<PassData | null>(null);
  const [secondsLeft, setSecondsLeft] = useState<number>(30);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchPass = useCallback(async () => {
    try {
      setError(null);
      const res = await apiClient.get<PassData>(`/pass/${appId}`);
      setPassData(res.data);
      setSecondsLeft(res.data.remaining_seconds);
    } catch {
      setError('Unable to load digital pass right now.');
    } finally {
      setLoading(false);
    }
  }, [appId]);

  useEffect(() => {
    fetchPass();
  }, [fetchPass]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setSecondsLeft((prev) => {
        if (prev <= 1) {
          fetchPass();
          return 30;
        }
        return prev - 1;
      });
    }, 1000);
    return () => window.clearInterval(timer);
  }, [fetchPass]);

  const handleDownloadQr = () => {
    if (!passData?.qr_image_data_url) return;
    const a = document.createElement('a');
    a.href = passData.qr_image_data_url;
    a.download = `${passData.app_id}_qr_pass.png`;
    a.click();
  };

  if (loading) {
    return (
      <div className="glass-card p-6 animate-pulse">
        <div className="h-6 w-48 rounded bg-sky-100" />
        <div className="mt-4 h-36 rounded-xl bg-sky-50" />
      </div>
    );
  }

  if (error || !passData) {
    return (
      <div className="glass-card p-5 text-sm text-rose-700 bg-rose-50 border-rose-200">
        {error || 'Digital pass unavailable.'}
      </div>
    );
  }

  const radius = 26;
  const circumference = 2 * Math.PI * radius;
  const progress = (secondsLeft / (passData.period || 30)) * circumference;
  const isRevoked = passData.status === 'REVOKED';

  return (
    <div className="overflow-hidden rounded-2xl border border-sky-200 bg-white shadow-soft">
      <div className="bg-gradient-to-r from-sky-50 via-blue-50 to-teal-50 px-6 py-4 border-b border-sky-100 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-sky-600 text-white shadow-sm">
            <KeyRound className="h-5 w-5" />
          </div>
          <div>
            <h3 className="font-display text-base font-bold text-[#0F172A]">
              Digital Permission Pass (QR + Rotating TOTP)
            </h3>
            <p className="text-xs font-medium text-sky-800">
              {passData.app_id} · {passData.algorithm} · Status: {passData.request_status}
            </p>
          </div>
        </div>

        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-bold ${
            isRevoked
              ? 'border-rose-300 bg-rose-50 text-rose-700'
              : passData.used || passData.status === 'USED'
              ? 'border-teal-300 bg-teal-50 text-[#0D9488]'
              : 'border-sky-300 bg-white text-sky-800'
          }`}
        >
          {isRevoked ? (
            <XCircle className="h-3.5 w-3.5" />
          ) : passData.used ? (
            <CheckCircle2 className="h-3.5 w-3.5" />
          ) : (
            <Lock className="h-3.5 w-3.5" />
          )}
          {isRevoked ? 'REVOKED' : passData.used ? 'VERIFIED & USED' : 'ACTIVE PASS'}
        </span>
      </div>

      <div className="p-6 grid gap-6 lg:grid-cols-12 items-center">
        {/* Metadata */}
        <div className="lg:col-span-5 space-y-3 text-sm">
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-sky-50/60 p-3 border border-sky-100">
              <p className="text-[11px] font-semibold uppercase text-slate-500">Student</p>
              <p className="mt-0.5 font-semibold text-[#0F172A]">{passData.student_name}</p>
              <p className="text-xs text-slate-600">{passData.registration_number}</p>
            </div>
            <div className="rounded-xl bg-sky-50/60 p-3 border border-sky-100">
              <p className="text-[11px] font-semibold uppercase text-slate-500">Category</p>
              <p className="mt-0.5 font-semibold text-[#0F172A]">{passData.category}</p>
              <p className="text-xs text-slate-600">{passData.department}</p>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-slate-50 p-3 border border-slate-200/70">
              <p className="text-[11px] font-semibold uppercase text-slate-500">Approved Venue</p>
              <p className="mt-0.5 font-semibold text-[#0F172A]">{passData.venue}</p>
            </div>
            <div className="rounded-xl bg-slate-50 p-3 border border-slate-200/70">
              <p className="text-[11px] font-semibold uppercase text-slate-500">Valid Window</p>
              <p className="mt-0.5 font-semibold text-[#0F172A]">{passData.date}</p>
              <p className="text-xs text-slate-600">{passData.time_slot}</p>
            </div>
          </div>
          <p className="text-[11px] leading-snug text-slate-500">{passData.security_note}</p>
        </div>

        {/* Backend-Generated Signed QR PNG (via Python qrcode) */}
        <div className="lg:col-span-3 flex flex-col items-center justify-center rounded-2xl border border-sky-200 bg-sky-50/40 p-4 text-center">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-sky-900 mb-2">
            <QrCode className="h-4 w-4 text-sky-600" />
            <span>Signed QR Pass</span>
          </div>
          <div className="rounded-xl bg-white p-2 border border-sky-100 shadow-xs">
            {passData.qr_image_data_url ? (
              <img
                src={passData.qr_image_data_url}
                alt={`QR pass for ${passData.app_id}`}
                className="h-36 w-36 object-contain"
              />
            ) : (
              <QRCodeSVG value={passData.qr_token} size={140} level="M" />
            )}
          </div>
          <div className="mt-2 flex items-center gap-2">
            <span className="text-[10px] font-mono text-slate-500">
              {passData.qr_reference || passData.pass_id}
            </span>
            {passData.qr_image_data_url && (
              <button
                type="button"
                onClick={handleDownloadQr}
                className="inline-flex items-center gap-1 rounded-md border border-sky-200 bg-white px-2 py-0.5 text-[10px] font-semibold text-sky-700 hover:bg-sky-50"
              >
                <Download className="h-3 w-3" />
                PNG
              </button>
            )}
          </div>
        </div>

        {/* Rotating 6-Digit TOTP Code + 30s Countdown Ring */}
        <div className="lg:col-span-4 flex flex-col items-center justify-center rounded-2xl border border-sky-200 bg-gradient-to-b from-sky-50 to-white p-5 text-center">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-sky-800">
            <ShieldCheck className="h-4 w-4 text-[#0D9488]" />
            <span>Rotating 6-Digit TOTP</span>
          </div>

          <div className="mt-3 font-mono text-4xl font-extrabold tracking-[0.22em] text-[#0F172A]">
            {passData.code}
          </div>

          <div className="mt-4 flex items-center gap-3">
            <div className="relative flex h-16 w-16 items-center justify-center">
              <svg className="h-16 w-16 -rotate-90" viewBox="0 0 64 64">
                <circle cx="32" cy="32" r={radius} fill="none" stroke="#DBEAFE" strokeWidth="5" />
                <circle
                  cx="32"
                  cy="32"
                  r={radius}
                  fill="none"
                  stroke={secondsLeft <= 5 ? '#0D9488' : '#0284C7'}
                  strokeWidth="5"
                  strokeLinecap="round"
                  strokeDasharray={circumference}
                  strokeDashoffset={circumference - progress}
                  className="transition-all duration-1000 linear"
                />
              </svg>
              <span className="absolute font-mono text-sm font-bold text-[#0F172A]">
                {secondsLeft}s
              </span>
            </div>

            <button
              type="button"
              onClick={fetchPass}
              className="btn-secondary px-3 py-1.5 text-xs"
              title="Refresh QR & TOTP"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default TotpPassCard;
