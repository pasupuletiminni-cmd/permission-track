import React, { useEffect, useRef, useState } from 'react';
import { Html5Qrcode } from 'html5-qrcode';
import jsQR from 'jsqr';
import { Camera, CameraOff, CheckCircle2, ImageUp, KeyRound, QrCode, ShieldCheck, XCircle } from 'lucide-react';
import apiClient, { getErrorMessage } from '../api/client';

async function decodeQrImageFile(file: File): Promise<string | null> {
  const objectUrl = URL.createObjectURL(file);
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error('Image load failed'));
      el.src = objectUrl;
    });

    const pad = 24;
    const canvas = document.createElement('canvas');
    canvas.width = img.naturalWidth + pad * 2;
    canvas.height = img.naturalHeight + pad * 2;
    const ctx = canvas.getContext('2d');
    if (ctx) {
      ctx.fillStyle = '#FFFFFF';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, pad, pad);
      const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
      const decoded = jsQR(imageData.data, imageData.width, imageData.height, {
        inversionAttempts: 'attemptBoth',
      });
      if (decoded?.data) {
        return decoded.data;
      }
    }

    const BarcodeDetectorCtor = (window as unknown as { BarcodeDetector?: new (opts?: { formats: string[] }) => { detect: (src: ImageBitmapSource) => Promise<Array<{ rawValue?: string }>> } }).BarcodeDetector;
    if (BarcodeDetectorCtor) {
      const detector = new BarcodeDetectorCtor({ formats: ['qr_code'] });
      const hits = await detector.detect(canvas);
      const hitText = hits.find((h) => h.rawValue)?.rawValue;
      if (hitText) return hitText;
    }

    const scanner = new Html5Qrcode('qr-file-decoder');
    try {
      const text = await scanner.scanFile(file, false);
      return text || null;
    } finally {
      try {
        scanner.clear();
      } catch {
        // ignore cleanup errors
      }
    }
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}

const VerifyPass: React.FC = () => {
  const [mode, setMode] = useState<'qr' | 'totp'>('qr');
  const [actionType, setActionType] = useState<'CHECK_IN' | 'CHECK_OUT'>('CHECK_IN');
  const [expectedVenue, setExpectedVenue] = useState('');
  const [qrToken, setQrToken] = useState('');
  const [appId, setAppId] = useState('');
  const [code, setCode] = useState('');
  const [scanning, setScanning] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<any[]>([]);

  const scannerRef = useRef<Html5Qrcode | null>(null);
  const scanLockRef = useRef<boolean>(false);

  const loadHistory = async () => {
    try {
      const res = await apiClient.get('/verify-pass/history');
      setHistory(res.data.verifications || []);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadHistory();
    return () => {
      if (scannerRef.current?.isScanning) {
        scannerRef.current.stop().catch(() => {});
      }
    };
  }, []);

  const stopCamera = async () => {
    if (scannerRef.current?.isScanning) {
      await scannerRef.current.stop().catch(() => {});
    }
    setScanning(false);
  };

  const verifyWithQrToken = async (tokenValue: string) => {
    setError(null);
    setResult(null);
    setLoading(true);
    try {
      const res = await apiClient.post('/verify-pass', {
        qr_token: tokenValue.trim(),
        expected_venue: expectedVenue.trim() || undefined,
        action: actionType,
      });
      setResult(res.data);
      setQrToken('');
      await loadHistory();
    } catch (err) {
      setError(getErrorMessage(err, 'QR verification failed.'));
      await loadHistory();
    } finally {
      setLoading(false);
    }
  };

  const startCamera = async () => {
    setCameraError(null);
    setError(null);
    scanLockRef.current = false;
    try {
      const scanner = new Html5Qrcode('qr-camera-reader');
      scannerRef.current = scanner;
      setScanning(true);
      await scanner.start(
        { facingMode: 'environment' },
        { fps: 10, qrbox: { width: 220, height: 220 } },
        async (decodedText) => {
          if (scanLockRef.current) return;
          scanLockRef.current = true;
          setQrToken(decodedText);
          await stopCamera();
          // Instant Scan-and-Verify: automatically triggers backend verification
          await verifyWithQrToken(decodedText);
        },
        () => {}
      );
    } catch {
      setScanning(false);
      setCameraError(
        'Camera unavailable or blocked (browsers require HTTPS or localhost camera permission). Upload a QR PNG image or use Manual 6-Digit TOTP below.'
      );
    }
  };

  const handleQrImageFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setCameraError(null);
    try {
      const decoded = await decodeQrImageFile(file);
      if (!decoded) {
        setError('Could not detect a valid QR code inside the selected image.');
        return;
      }
      setQrToken(decoded);
      await verifyWithQrToken(decoded);
    } catch {
      setError('Could not detect a valid QR code inside the selected image.');
    } finally {
      e.target.value = '';
    }
  };

  const handleManualVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    if (mode === 'qr') {
      await verifyWithQrToken(qrToken);
      return;
    }
    setError(null);
    setResult(null);
    setLoading(true);
    try {
      const res = await apiClient.post('/verify-pass', {
        code: code.trim(),
        app_id: appId.trim() || undefined,
        expected_venue: expectedVenue.trim() || undefined,
        action: actionType,
      });
      setResult(res.data);
      setCode('');
      await loadHistory();
    } catch (err) {
      setError(getErrorMessage(err, 'TOTP verification failed.'));
      await loadHistory();
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-5xl space-y-6">
      <div>
        <p className="text-xs font-bold uppercase tracking-wider text-sky-700">
          Guard / Lab In-Charge Scan-and-Verify Terminal
        </p>
        <h1 className="mt-1 font-display text-2xl font-extrabold text-[#0F172A]">
          Instant QR Pass & 6-Digit TOTP Verification
        </h1>
        <p className="text-sm text-slate-600">
          Scanning a QR code immediately triggers backend verification and logs entry/exit in MongoDB.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-6 glass-card p-6 space-y-4">
          <div className="grid grid-cols-2 gap-2 rounded-xl bg-sky-50 p-1 border border-sky-100">
            <button
              type="button"
              onClick={() => setMode('qr')}
              className={`rounded-lg py-2 text-xs font-bold flex items-center justify-center gap-1.5 ${
                mode === 'qr' ? 'bg-white text-sky-800 shadow-xs' : 'text-slate-600'
              }`}
            >
              <QrCode className="h-4 w-4" /> Scan / Upload QR
            </button>
            <button
              type="button"
              onClick={() => {
                stopCamera();
                setMode('totp');
              }}
              className={`rounded-lg py-2 text-xs font-bold flex items-center justify-center gap-1.5 ${
                mode === 'totp' ? 'bg-white text-sky-800 shadow-xs' : 'text-slate-600'
              }`}
            >
              <KeyRound className="h-4 w-4" /> Manual 6-Digit TOTP
            </button>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 text-xs">
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Checkpoint Action</label>
              <div className="flex gap-1.5">
                {(['CHECK_IN', 'CHECK_OUT'] as const).map((act) => (
                  <button
                    key={act}
                    type="button"
                    onClick={() => setActionType(act)}
                    className={`flex-1 rounded-lg py-2 font-bold transition ${
                      actionType === act ? 'bg-sky-600 text-white' : 'bg-sky-50 text-slate-700 border border-sky-200'
                    }`}
                  >
                    {act === 'CHECK_IN' ? 'Entry' : 'Exit'}
                  </button>
                ))}
              </div>
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Checkpoint Venue (Optional)</label>
              <input
                type="text"
                value={expectedVenue}
                onChange={(e) => setExpectedVenue(e.target.value)}
                placeholder="Any venue (e.g. Sagara AI Lab)"
                className="input-light py-2 text-xs"
              />
            </div>
          </div>

          {mode === 'qr' && (
            <div className="space-y-3">
              <div
                id="qr-camera-reader"
                className="overflow-hidden rounded-2xl border border-sky-200 bg-sky-50/40 min-h-[160px] flex items-center justify-center text-xs text-slate-500"
              >
                {!scanning && 'Camera preview ready — click Start Camera Scan or upload a QR PNG'}
              </div>
              <div id="qr-file-decoder" className="sr-only" />

              <div className="flex flex-wrap gap-2">
                {!scanning ? (
                  <button type="button" onClick={startCamera} className="btn-primary flex-1 text-xs">
                    <Camera className="h-4 w-4" /> Start Camera Scan
                  </button>
                ) : (
                  <button type="button" onClick={stopCamera} className="btn-secondary flex-1 text-xs">
                    <CameraOff className="h-4 w-4" /> Stop Camera
                  </button>
                )}

                <label className="btn-secondary text-xs cursor-pointer">
                  <ImageUp className="h-4 w-4" /> Scan QR Image
                  <input type="file" accept="image/png,image/jpeg" onChange={handleQrImageFile} className="hidden" />
                </label>
              </div>

              {cameraError && (
                <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-[11px] text-amber-900">
                  {cameraError}
                </p>
              )}
            </div>
          )}

          <form onSubmit={handleManualVerify} className="space-y-3">
            {mode === 'qr' ? (
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Manual QR Token Fallback
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={qrToken}
                    onChange={(e) => setQrToken(e.target.value)}
                    placeholder="Paste PTQR1.... token if needed"
                    className="input-light font-mono text-xs flex-1"
                  />
                  <button type="submit" disabled={loading || !qrToken.trim()} className="btn-teal text-xs shrink-0">
                    Verify
                  </button>
                </div>
              </div>
            ) : (
              <>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Application ID (Optional — auto-matches active pass if blank)
                  </label>
                  <input
                    type="text"
                    value={appId}
                    onChange={(e) => setAppId(e.target.value)}
                    placeholder="e.g. PT-2026-0001"
                    className="input-light font-mono"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    6-Digit Rotating Code
                  </label>
                  <input
                    type="text"
                    required
                    maxLength={6}
                    value={code}
                    onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                    placeholder="000000"
                    className="input-light text-center font-mono text-2xl font-extrabold tracking-[0.35em]"
                  />
                </div>
                <button
                  type="submit"
                  disabled={loading || code.length !== 6}
                  className="btn-teal w-full py-3"
                >
                  <ShieldCheck className="h-4 w-4" />
                  {loading ? 'Verifying...' : `Verify TOTP (${actionType})`}
                </button>
              </>
            )}
          </form>

          {error && (
            <div className="flex items-start gap-2.5 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-xs font-semibold text-rose-800">
              <XCircle className="h-5 w-5 shrink-0 text-rose-600" />
              <span>{error}</span>
            </div>
          )}

          {result && (
            <div className="rounded-2xl border border-teal-300 bg-teal-50 p-4 space-y-2 text-xs text-teal-950">
              <div className="flex items-center gap-2 font-bold text-sm text-[#0D9488]">
                <CheckCircle2 className="h-5 w-5" />
                <span>{result.message}</span>
              </div>
              <p>
                <strong>Student:</strong> {result.pass_details.student_name} (
                {result.pass_details.registration_number || result.pass_details.roll_number})
              </p>
              <p><strong>Category:</strong> {result.pass_details.category}</p>
              <p>
                <strong>Venue & Time:</strong> {result.pass_details.venue} ·{' '}
                {result.pass_details.date} ({result.pass_details.time_slot})
              </p>
            </div>
          )}
        </div>

        {/* Verification History */}
        <div className="lg:col-span-6 glass-card p-6 space-y-3">
          <h2 className="font-display text-base font-bold text-[#0F172A]">
            Live Checkpoint Verification History
          </h2>
          <div className="space-y-2 max-h-[540px] overflow-y-auto">
            {history.length === 0 ? (
              <p className="text-xs text-slate-500 py-8 text-center">No verification attempts yet.</p>
            ) : (
              history.map((v) => (
                <div
                  key={v.verification_id}
                  className={`rounded-xl border p-3 text-xs ${
                    v.success ? 'border-teal-200 bg-teal-50/50' : 'border-rose-200 bg-rose-50/50'
                  }`}
                >
                  <div className="flex items-center justify-between font-bold">
                    <span className="font-mono text-[#0F172A]">
                      {v.app_id} · {v.mode || 'TOTP'} ({v.action || 'VERIFY'})
                    </span>
                    <span className={v.success ? 'text-[#0D9488]' : 'text-rose-700'}>
                      {v.verification_status || (v.success ? 'VALID' : 'BLOCKED')}
                    </span>
                  </div>
                  <p className="mt-1 text-slate-700">{v.reason}</p>
                  <p className="mt-1 text-[11px] text-slate-400">
                    {new Date(v.timestamp).toLocaleString()} · Verifier: {v.verifier_name}
                  </p>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default VerifyPass;
