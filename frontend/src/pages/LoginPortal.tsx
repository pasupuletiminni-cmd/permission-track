import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import axios from 'axios';
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Eye,
  EyeOff,
  GraduationCap,
  KeyRound,
  Lock,
  MailCheck,
  RefreshCw,
  ShieldCheck,
  UserCheck,
  UserPlus,
  Users,
} from 'lucide-react';
import apiClient, { getErrorMessage } from '../api/client';
import { getDefaultHomeForRole, useAuth } from '../context/AuthContext';
import { runDeduplicatedVerification } from './VerifyEmailPage';

type PortalType = 'student' | 'faculty' | 'hod_admin' | 'verifier';

const PORTAL_META: Record<
  PortalType,
  {
    title: string;
    subtitle: string;
    badge: string;
    icon: React.ReactNode;
    placeholder: string;
    accentClass: string;
  }
> = {
  student: {
    title: 'Student Portal',
    subtitle: 'Apply for campus permissions, check 75% eligibility, track approvals, and access your QR + TOTP pass.',
    badge: 'Student Role',
    icon: <GraduationCap className="h-6 w-6" />,
    placeholder: 'College Email or Registration Number (e.g. CS23B101)',
    accentClass: 'from-sky-500 to-blue-600',
  },
  faculty: {
    title: 'Faculty / Coordinator Portal',
    subtitle: 'Review assigned student applications, inspect AI proof analysis, and approve or request details.',
    badge: 'Faculty / Coordinator Role',
    icon: <UserCheck className="h-6 w-6" />,
    placeholder: 'Official Email or Employee ID',
    accentClass: 'from-sky-600 to-indigo-600',
  },
  hod_admin: {
    title: 'HOD / Admin Portal',
    subtitle: 'Manage department approvals, staff invitations, workflows, attendance CSVs, and SHA-256 audit chains.',
    badge: 'HOD / Administrator Role',
    icon: <Users className="h-6 w-6" />,
    placeholder: 'Official Email or Employee ID',
    accentClass: 'from-teal-600 to-sky-600',
  },
  verifier: {
    title: 'Guard / Lab Pass Verifier',
    subtitle: 'Scan signed QR passes or verify rotating 6-digit TOTP codes and record entry/exit logs.',
    badge: 'Guard / Verifier Role',
    icon: <KeyRound className="h-6 w-6" />,
    placeholder: 'Verifier Email or Employee ID',
    accentClass: 'from-sky-500 to-teal-600',
  },
};

const loginSchema = z.object({
  identifier: z.string().min(2, 'Enter your email, registration number, or employee ID.'),
  password: z.string().min(1, 'Password is required.'),
});

const passwordRule = z
  .string()
  .min(8, 'Password must be at least 8 characters.')
  .regex(/[A-Z]/, 'Include at least 1 uppercase letter.')
  .regex(/[a-z]/, 'Include at least 1 lowercase letter.')
  .regex(/\d/, 'Include at least 1 number.')
  .regex(/[^A-Za-z0-9]/, 'Include at least 1 special character.');

const studentSignupSchema = z
  .object({
    full_name: z.string().min(2, 'Full name is required.'),
    email: z.string().email('Enter a valid college email address.'),
    registration_number: z.string().min(3, 'Student registration / roll number is required.'),
    department: z.string().min(2, 'Department is required.'),
    year: z.string().min(1, 'Year of study is required.'),
    phone_number: z.string().min(7, 'Valid phone number is required.'),
    password: passwordRule,
    confirm_password: z.string(),
  })
  .refine((d) => d.password === d.confirm_password, {
    message: 'Passwords do not match.',
    path: ['confirm_password'],
  });

const staffSignupSchema = z
  .object({
    full_name: z.string().min(2, 'Full name is required.'),
    email: z.string().email('Enter a valid official email address.'),
    employee_id: z.string().min(2, 'Employee ID is required.'),
    department: z.string().min(2, 'Department is required.'),
    designation: z.string().min(2, 'Designation is required.'),
    invitation_code: z.string().min(6, 'Admin-issued invitation code is required.'),
    password: passwordRule,
    confirm_password: z.string(),
  })
  .refine((d) => d.password === d.confirm_password, {
    message: 'Passwords do not match.',
    path: ['confirm_password'],
  });

const LoginPortal: React.FC = () => {
  const { portal: routePortal } = useParams<{ portal: string }>();
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const { login, registerAccount } = useAuth();

  const portal: PortalType =
    routePortal && routePortal in PORTAL_META ? (routePortal as PortalType) : 'student';
  const meta = PORTAL_META[portal];

  const redirectState = location.state as { from?: string; authRequiredMessage?: string } | null;
  const initialVerifyTok = searchParams.get('verify_token') || '';
  const initialResetTok = searchParams.get('reset_token') || '';

  const [mode, setMode] = useState<'login' | 'signup' | 'verify' | 'forgot'>(
    initialVerifyTok ? 'verify' : initialResetTok ? 'forgot' : 'login'
  );
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [resendLoading, setResendLoading] = useState(false);
  const [error, setError] = useState<string | null>(redirectState?.authRequiredMessage || null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);
  const [needsVerificationHint, setNeedsVerificationHint] = useState(false);

  const [pendingVerifyEmail, setPendingVerifyEmail] = useState('');
  const [emailDeliveryStatus, setEmailDeliveryStatus] = useState<'sent' | 'not_configured' | 'failed' | null>(null);
  const [emailDeliveryError, setEmailDeliveryError] = useState<string | null>(null);
  const [emailServiceConfig, setEmailServiceConfig] = useState<{ configured: boolean; provider?: string | null; message?: string } | null>(null);
  const [showManualTokenInput, setShowManualTokenInput] = useState(false);
  const [verifyTokenInput, setVerifyTokenInput] = useState(initialVerifyTok);
  const [forgotId, setForgotId] = useState('');
  const [resetTokenInput, setResetTokenInput] = useState(initialResetTok);
  const [newPasswordInput, setNewPasswordInput] = useState('');
  const [confirmNewPassInput, setConfirmNewPassInput] = useState('');

  useEffect(() => {
    apiClient
      .get('/auth/email-status')
      .then((res) => setEmailServiceConfig(res.data))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!initialVerifyTok) return;
    let active = true;
    setLoading(true);
    setError(null);
    runDeduplicatedVerification(initialVerifyTok).then((outcome) => {
      if (!active) return;
      setLoading(false);
      if (outcome.outcome === 'verified') {
        setInfoMsg(outcome.message);
        setMode('login');
      } else {
        setError(outcome.message);
        setMode('verify');
      }
    });
    return () => {
      active = false;
    };
  }, [initialVerifyTok]);

  const loginForm = useForm<z.infer<typeof loginSchema>>({
    resolver: zodResolver(loginSchema),
  });

  const studentForm = useForm<z.infer<typeof studentSignupSchema>>({
    resolver: zodResolver(studentSignupSchema),
    defaultValues: {
      department: 'Computer Science & Engineering',
      year: '3rd Year',
    },
  });

  const staffForm = useForm<z.infer<typeof staffSignupSchema>>({
    resolver: zodResolver(staffSignupSchema),
    defaultValues: {
      department: 'Computer Science & Engineering',
    },
  });

  const onLoginSubmit = async (values: z.infer<typeof loginSchema>) => {
    setError(null);
    setInfoMsg(null);
    setNeedsVerificationHint(false);
    setLoading(true);
    try {
      const loggedUser = await login(values.identifier, values.password, portal);
      navigate(getDefaultHomeForRole(loggedUser.role), { replace: true });
    } catch (err) {
      const msg = getErrorMessage(err, 'Login failed. Please verify your credentials.');
      setError(msg);
      if (axios.isAxiosError(err) && err.response?.status === 403 && msg.toLowerCase().includes('not verified')) {
        setNeedsVerificationHint(true);
        if (values.identifier.includes('@')) {
          setPendingVerifyEmail(values.identifier.trim().toLowerCase());
        }
      }
    } finally {
      setLoading(false);
    }
  };

  const applyPostSignupVerificationState = (res: Awaited<ReturnType<typeof registerAccount>>, submittedEmail: string) => {
    setPendingVerifyEmail(submittedEmail.trim().toLowerCase());
    setVerifyTokenInput('');
    setShowManualTokenInput(false);
    setNeedsVerificationHint(false);
    if (res.email_sent) {
      setEmailDeliveryStatus('sent');
      setEmailDeliveryError(null);
      setInfoMsg(
        `Verification email sent to ${submittedEmail}. Open your inbox and click "Approve & Verify My Email" to activate your account.`
      );
    } else {
      setEmailDeliveryStatus(res.email_status || 'not_configured');
      setEmailDeliveryError(
        res.email_error ||
          'No email delivery provider is configured yet (SMTP or Resend/Brevo API credentials missing in backend/.env).'
      );
      setInfoMsg(null);
    }
    setMode('verify');
  };

  const onStudentSignup = async (values: z.infer<typeof studentSignupSchema>) => {
    setError(null);
    setInfoMsg(null);
    setLoading(true);
    try {
      const res = await registerAccount({ ...values, role: 'student' });
      if (res.verification_required) {
        applyPostSignupVerificationState(res, values.email);
      } else if (res.user) {
        navigate(getDefaultHomeForRole(res.user.role), { replace: true });
      }
    } catch (err) {
      setError(getErrorMessage(err, 'Student registration failed.'));
    } finally {
      setLoading(false);
    }
  };

  const onStaffSignup = async (values: z.infer<typeof staffSignupSchema>) => {
    setError(null);
    setInfoMsg(null);
    setLoading(true);
    try {
      const res = await registerAccount(values);
      if (res.verification_required) {
        applyPostSignupVerificationState(res, values.email);
      } else if (res.user) {
        navigate(getDefaultHomeForRole(res.user.role), { replace: true });
      }
    } catch (err) {
      setError(getErrorMessage(err, 'Staff registration failed.'));
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyEmail = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMsg(null);
    const cleaned = verifyTokenInput.trim();
    if (!cleaned || cleaned.includes('@')) {
      setError('Invalid verification link or token. Use Resend Verification Email below or open the link from your inbox.');
      return;
    }
    setLoading(true);
    try {
      const outcome = await runDeduplicatedVerification(cleaned, pendingVerifyEmail || undefined);
      if (outcome.outcome === 'verified') {
        setInfoMsg(outcome.message);
        setMode('login');
      } else {
        setError(outcome.message);
      }
    } finally {
      setLoading(false);
    }
  };

  const handleResendVerification = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMsg(null);
    const emailClean = pendingVerifyEmail.trim().toLowerCase();
    if (!emailClean || !emailClean.includes('@')) {
      setError('Please enter your registered college email address to resend verification.');
      return;
    }
    setResendLoading(true);
    try {
      const res = await apiClient.post('/auth/resend-verification', { email: emailClean });
      setEmailDeliveryStatus('sent');
      setEmailDeliveryError(null);
      setInfoMsg(res.data?.message || `Verification email sent successfully to ${emailClean}.`);
    } catch (err) {
      const msg = getErrorMessage(err, 'Unable to send verification email.');
      if (axios.isAxiosError(err) && err.response?.status === 503) {
        const errCode = err.response.data?.error_code;
        setEmailDeliveryStatus(errCode === 'SMTP_NOT_CONFIGURED' ? 'not_configured' : 'failed');
        setEmailDeliveryError(msg);
      } else {
        setEmailDeliveryStatus(null);
        setEmailDeliveryError(null);
        setError(msg);
      }
    } finally {
      setResendLoading(false);
    }
  };

  const handleRequestReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMsg(null);
    setLoading(true);
    try {
      const res = await apiClient.post('/auth/forgot-password', { identifier: forgotId });
      const devTok = res.data.dev_reset_token;
      setInfoMsg(
        devTok ? `${res.data.message} (SMTP unconfigured — dev reset token: ${devTok})` : res.data.message
      );
      if (devTok) setResetTokenInput(devTok);
    } catch (err) {
      setError(getErrorMessage(err, 'Unable to initiate password reset.'));
    } finally {
      setLoading(false);
    }
  };

  const handleCompleteReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiClient.post('/auth/reset-password', {
        token: resetTokenInput,
        new_password: newPasswordInput,
        confirm_password: confirmNewPassInput,
      });
      setInfoMsg(res.data.message);
      setMode('login');
    } catch (err) {
      setError(getErrorMessage(err, 'Unable to reset password.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen sky-gradient-hero px-4 py-8 sm:px-6 lg:px-8 flex flex-col justify-center">
      <div className="mx-auto w-full max-w-5xl">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
          <Link
            to="/"
            className="inline-flex items-center gap-2 rounded-xl border border-sky-200 bg-white px-3.5 py-2 text-xs font-semibold text-sky-800 shadow-xs hover:bg-sky-50"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Home
          </Link>

          <div className="flex flex-wrap gap-1.5 rounded-2xl border border-sky-200 bg-white p-1.5 shadow-xs">
            {(Object.keys(PORTAL_META) as PortalType[]).map((key) => (
              <Link
                key={key}
                to={`/login/${key}`}
                onClick={() => {
                  setError(null);
                  setInfoMsg(null);
                }}
                className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                  portal === key
                    ? 'bg-sky-600 text-white shadow-xs'
                    : 'text-slate-600 hover:bg-sky-50 hover:text-sky-800'
                }`}
              >
                {key === 'student'
                  ? 'Student'
                  : key === 'faculty'
                  ? 'Faculty / Coordinator'
                  : key === 'hod_admin'
                  ? 'HOD / Admin'
                  : 'Guard'}
              </Link>
            ))}
          </div>
        </div>

        <div className="grid overflow-hidden rounded-3xl border border-sky-200 bg-white shadow-xl shadow-sky-100/70 lg:grid-cols-12">
          {/* Portal Summary Side */}
          <div className="lg:col-span-5 bg-gradient-to-br from-sky-50 via-blue-50 to-white p-8 border-b lg:border-b-0 lg:border-r border-sky-100 flex flex-col justify-between">
            <div>
              <div className="flex items-center gap-2.5">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-sky-600 text-white shadow-sm">
                  <ShieldCheck className="h-5 w-5" />
                </div>
                <span className="font-display text-lg font-bold text-[#0F172A]">
                  Permission Track
                </span>
              </div>

              <div
                className={`mt-8 inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br ${meta.accentClass} text-white shadow-sm`}
              >
                {meta.icon}
              </div>

              <span className="mt-4 inline-block rounded-full border border-sky-200 bg-white px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-sky-700">
                {meta.badge}
              </span>

              <h1 className="mt-3 font-display text-2xl font-extrabold text-[#0F172A]">
                {meta.title}
              </h1>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">{meta.subtitle}</p>
            </div>

            <div className="mt-8 rounded-2xl border border-sky-200 bg-white p-4 space-y-2 text-xs text-slate-600">
              <p className="font-bold text-[#0F172A]">Authentication Security</p>
              <p>• Sessions use HttpOnly cookies with CSRF protection — no passwords or tokens stored in localStorage.</p>
              <p>• Login attempts are rate-limited against brute-force attacks.</p>
              <p>• Staff sign-up requires an Administrator-issued invitation code.</p>
            </div>
          </div>

          {/* Right Auth Form Side */}
          <div className="lg:col-span-7 p-8 sm:p-10 space-y-5">
            {/* Login / Sign Up Switcher */}
            <div className="grid grid-cols-2 gap-2 rounded-2xl border border-sky-100 bg-sky-50/70 p-1.5">
              <button
                type="button"
                onClick={() => {
                  setMode('login');
                  setError(null);
                }}
                className={`rounded-xl py-2 text-xs font-bold transition flex items-center justify-center gap-1.5 ${
                  mode === 'login' ? 'bg-white text-sky-800 shadow-xs' : 'text-slate-600 hover:text-sky-800'
                }`}
              >
                <Lock className="h-3.5 w-3.5" />
                Login (Existing User)
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('signup');
                  setError(null);
                }}
                className={`rounded-xl py-2 text-xs font-bold transition flex items-center justify-center gap-1.5 ${
                  mode === 'signup' ? 'bg-white text-sky-800 shadow-xs' : 'text-slate-600 hover:text-sky-800'
                }`}
              >
                <UserPlus className="h-3.5 w-3.5" />
                Sign Up (New Account)
              </button>
            </div>

            {error && (
              <div className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs font-medium text-rose-800 space-y-2">
                <div className="flex items-start gap-2.5">
                  <AlertCircle className="h-4 w-4 shrink-0 text-rose-600 mt-0.5" />
                  <span>{error}</span>
                </div>
                {needsVerificationHint && mode === 'login' && (
                  <button
                    type="button"
                    onClick={() => {
                      setError(null);
                      setMode('verify');
                    }}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-white border border-rose-200 px-2.5 py-1 text-[11px] font-bold text-rose-700 hover:bg-rose-100"
                  >
                    <MailCheck className="h-3.5 w-3.5" />
                    Resend or Complete Email Verification
                  </button>
                )}
              </div>
            )}

            {infoMsg && (
              <div className="flex items-start gap-2.5 rounded-xl border border-teal-200 bg-teal-50 p-3.5 text-xs font-medium text-teal-900 break-all">
                <CheckCircle2 className="h-4 w-4 shrink-0 text-[#0D9488] mt-0.5" />
                <span>{infoMsg}</span>
              </div>
            )}

            {mode === 'login' && (
              <form onSubmit={loginForm.handleSubmit(onLoginSubmit)} className="space-y-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                    Email / Student Registration Number / Employee ID
                  </label>
                  <input
                    type="text"
                    placeholder={meta.placeholder}
                    className="input-light"
                    {...loginForm.register('identifier')}
                  />
                  {loginForm.formState.errors.identifier && (
                    <p className="mt-1 text-xs text-rose-600">{loginForm.formState.errors.identifier.message}</p>
                  )}
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <label className="block text-xs font-semibold text-slate-700">Password</label>
                    <div className="flex gap-3">
                      <button
                        type="button"
                        onClick={() => setMode('verify')}
                        className="text-xs font-semibold text-teal-700 hover:underline"
                      >
                        Verify Email
                      </button>
                      <button
                        type="button"
                        onClick={() => setMode('forgot')}
                        className="text-xs font-semibold text-sky-700 hover:underline"
                      >
                        Forgot password?
                      </button>
                    </div>
                  </div>
                  <div className="relative">
                    <input
                      type={showPassword ? 'text' : 'password'}
                      placeholder="Enter your password"
                      className="input-light pr-10"
                      {...loginForm.register('password')}
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((p) => !p)}
                      className="absolute right-3 top-2.5 text-slate-400 hover:text-slate-600"
                      aria-label="Toggle password visibility"
                    >
                      {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                  {loginForm.formState.errors.password && (
                    <p className="mt-1 text-xs text-rose-600">{loginForm.formState.errors.password.message}</p>
                  )}
                </div>

                <button type="submit" disabled={loading} className="btn-primary w-full py-3">
                  <Lock className="h-4 w-4" />
                  {loading ? 'Authenticating...' : `Sign In to ${meta.title}`}
                </button>
              </form>
            )}

            {mode === 'signup' && portal === 'student' && (
              <form onSubmit={studentForm.handleSubmit(onStudentSignup)} className="space-y-3.5">
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
                    <input type="text" placeholder="Aarav Sharma" className="input-light" {...studentForm.register('full_name')} />
                    {studentForm.formState.errors.full_name && (
                      <p className="mt-1 text-xs text-rose-600">{studentForm.formState.errors.full_name.message}</p>
                    )}
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Registration / Roll No</label>
                    <input type="text" placeholder="CS23B199" className="input-light" {...studentForm.register('registration_number')} />
                    {studentForm.formState.errors.registration_number && (
                      <p className="mt-1 text-xs text-rose-600">{studentForm.formState.errors.registration_number.message}</p>
                    )}
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">College Email</label>
                    <input type="email" placeholder="student@campus.edu" className="input-light" {...studentForm.register('email')} />
                    {studentForm.formState.errors.email && (
                      <p className="mt-1 text-xs text-rose-600">{studentForm.formState.errors.email.message}</p>
                    )}
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Phone Number</label>
                    <input type="tel" placeholder="+91-9876543210" className="input-light" {...studentForm.register('phone_number')} />
                    {studentForm.formState.errors.phone_number && (
                      <p className="mt-1 text-xs text-rose-600">{studentForm.formState.errors.phone_number.message}</p>
                    )}
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Department</label>
                    <input type="text" className="input-light" {...studentForm.register('department')} />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Year of Study</label>
                    <select className="input-light" {...studentForm.register('year')}>
                      <option>1st Year</option>
                      <option>2nd Year</option>
                      <option>3rd Year</option>
                      <option>4th Year</option>
                    </select>
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Password</label>
                    <input type="password" placeholder="Min 8 chars, upper, lower, # & symbol" className="input-light" {...studentForm.register('password')} />
                    {studentForm.formState.errors.password && (
                      <p className="mt-1 text-xs text-rose-600">{studentForm.formState.errors.password.message}</p>
                    )}
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Confirm Password</label>
                    <input type="password" placeholder="Re-enter password" className="input-light" {...studentForm.register('confirm_password')} />
                    {studentForm.formState.errors.confirm_password && (
                      <p className="mt-1 text-xs text-rose-600">{studentForm.formState.errors.confirm_password.message}</p>
                    )}
                  </div>
                </div>

                <button type="submit" disabled={loading} className="btn-primary w-full py-3">
                  {loading ? 'Creating Student Account...' : 'Create Student Account'}
                </button>
              </form>
            )}

            {mode === 'signup' && portal !== 'student' && (
              <form onSubmit={staffForm.handleSubmit(onStaffSignup)} className="space-y-3.5">
                <div className="rounded-xl border border-sky-200 bg-sky-50 p-3 text-xs text-sky-900 space-y-1">
                  <p>
                    Staff sign-up requires a single-use <code className="font-mono font-bold">PT-INV-XXXXXXXX</code> code generated by an Administrator in <strong>Admin Dashboard → Users & Staff Invitations</strong>.
                  </p>
                  <p className="text-[11px] text-sky-800">
                    Your assigned role (Faculty, Coordinator, HOD, Admin, or Guard) comes from that invitation code.
                  </p>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
                    <input type="text" placeholder="Dr. Kavita Iyer" className="input-light" {...staffForm.register('full_name')} />
                    {staffForm.formState.errors.full_name && (
                      <p className="mt-1 text-xs text-rose-600">{staffForm.formState.errors.full_name.message}</p>
                    )}
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Employee ID</label>
                    <input type="text" placeholder="EMP-FAC-909" className="input-light" {...staffForm.register('employee_id')} />
                    {staffForm.formState.errors.employee_id && (
                      <p className="mt-1 text-xs text-rose-600">{staffForm.formState.errors.employee_id.message}</p>
                    )}
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Official College Email</label>
                    <input type="email" placeholder="staff@campus.edu" className="input-light" {...staffForm.register('email')} />
                    {staffForm.formState.errors.email && (
                      <p className="mt-1 text-xs text-rose-600">{staffForm.formState.errors.email.message}</p>
                    )}
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Admin Invitation Code</label>
                    <input type="text" placeholder="PT-INV-XXXXXXXX" className="input-light font-mono" {...staffForm.register('invitation_code')} />
                    {staffForm.formState.errors.invitation_code && (
                      <p className="mt-1 text-xs text-rose-600">{staffForm.formState.errors.invitation_code.message}</p>
                    )}
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Department</label>
                    <input type="text" className="input-light" {...staffForm.register('department')} />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Designation</label>
                    <input type="text" placeholder="Assistant Professor" className="input-light" {...staffForm.register('designation')} />
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Password</label>
                    <input type="password" className="input-light" {...staffForm.register('password')} />
                    {staffForm.formState.errors.password && (
                      <p className="mt-1 text-xs text-rose-600">{staffForm.formState.errors.password.message}</p>
                    )}
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Confirm Password</label>
                    <input type="password" className="input-light" {...staffForm.register('confirm_password')} />
                    {staffForm.formState.errors.confirm_password && (
                      <p className="mt-1 text-xs text-rose-600">{staffForm.formState.errors.confirm_password.message}</p>
                    )}
                  </div>
                </div>

                <button type="submit" disabled={loading} className="btn-primary w-full py-3">
                  {loading ? 'Provisioning Staff Account...' : 'Register with Invitation Code'}
                </button>
              </form>
            )}

            {mode === 'verify' && (
              <div className="space-y-4">
                <div className="flex items-center gap-2 text-sm font-bold text-[#0F172A]">
                  <MailCheck className="h-5 w-5 text-[#0D9488]" />
                  <span>Inbox Email Confirmation Required</span>
                </div>

                {emailDeliveryStatus === 'sent' && (
                  <div className="rounded-2xl border border-teal-200 bg-teal-50 p-4 text-xs text-teal-950 space-y-1">
                    <p className="font-bold text-[#0D9488]">Approval Email Dispatched to Your Inbox</p>
                    <p>
                      Open the email sent to <strong>{pendingVerifyEmail}</strong> and click{' '}
                      <strong>Approve &amp; Verify My Email</strong> to confirm ownership and activate your portal access.
                    </p>
                  </div>
                )}

                {((emailDeliveryStatus && emailDeliveryStatus !== 'sent') ||
                  (emailDeliveryStatus === null && emailServiceConfig && !emailServiceConfig.configured)) && (
                  <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-950 space-y-2">
                    <p className="font-bold flex items-center gap-1.5 text-amber-900">
                      <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
                      {emailDeliveryStatus === 'failed'
                        ? 'Unable to send verification email — Delivery failed'
                        : 'Email delivery is not configured on this server yet'}
                    </p>
                    <p>{emailDeliveryError || emailServiceConfig?.message}</p>
                    <p className="text-[11px] text-amber-800">
                      Accounts cannot be verified without receiving the confirmation link in the registered email inbox.
                      Run <code className="font-mono font-semibold">python setup_email.py</code> inside{' '}
                      <code className="font-mono font-semibold">backend/</code> (or configure Gmail App Password / Resend / Brevo in{' '}
                      <code className="font-mono font-semibold">backend/.env</code>), then click <strong>Resend Verification Email</strong>.
                    </p>
                  </div>
                )}

                <form onSubmit={handleResendVerification} className="rounded-2xl border border-sky-100 bg-sky-50/50 p-4 space-y-3">
                  <div>
                    <label htmlFor="verify-resend-email" className="block text-xs font-semibold text-slate-700 mb-1">
                      Registered College Email Address
                    </label>
                    <input
                      id="verify-resend-email"
                      type="email"
                      required
                      value={pendingVerifyEmail}
                      onChange={(e) => setPendingVerifyEmail(e.target.value)}
                      placeholder="student@campus.edu"
                      className="input-light"
                    />
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button type="submit" disabled={resendLoading || loading} className="btn-primary flex-1 justify-center">
                      <RefreshCw className={`h-4 w-4 ${resendLoading ? 'animate-spin' : ''}`} />
                      {resendLoading ? 'Sending Verification Email...' : 'Resend Verification Email'}
                    </button>
                    <button type="button" onClick={() => setMode('login')} className="btn-secondary">
                      Back to Login
                    </button>
                  </div>
                </form>

                <div className="border-t border-sky-100 pt-3">
                  <button
                    type="button"
                    onClick={() => setShowManualTokenInput((p) => !p)}
                    className="text-xs font-semibold text-sky-700 hover:underline"
                  >
                    {showManualTokenInput ? 'Hide manual token verification' : 'Verify using a token string instead'}
                  </button>

                  {showManualTokenInput && (
                    <form onSubmit={handleVerifyEmail} className="mt-3 space-y-2.5">
                      <div>
                        <label htmlFor="manual-verify-token" className="block text-xs font-semibold text-slate-700 mb-1">
                          Verification Token (from email link — not your email address)
                        </label>
                        <input
                          id="manual-verify-token"
                          type="text"
                          required
                          value={verifyTokenInput}
                          onChange={(e) => setVerifyTokenInput(e.target.value)}
                          placeholder="Paste token parameter from verification link"
                          className="input-light font-mono text-xs"
                        />
                      </div>
                      <button type="submit" disabled={loading} className="btn-teal w-full justify-center">
                        {loading ? 'Verifying...' : 'Confirm Email Verification'}
                      </button>
                    </form>
                  )}
                </div>
              </div>
            )}

            {mode === 'forgot' && (
              <div className="space-y-4">
                <form onSubmit={handleRequestReset} className="space-y-3">
                  <label className="block text-xs font-semibold text-slate-700">
                    Registered Email / Identifier
                  </label>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      required
                      value={forgotId}
                      onChange={(e) => setForgotId(e.target.value)}
                      placeholder="Enter your email"
                      className="input-light"
                    />
                    <button type="submit" disabled={loading} className="btn-secondary shrink-0">
                      Send Link / Token
                    </button>
                  </div>
                </form>

                <form onSubmit={handleCompleteReset} className="space-y-3 border-t border-sky-100 pt-4">
                  <input
                    type="text"
                    required
                    value={resetTokenInput}
                    onChange={(e) => setResetTokenInput(e.target.value)}
                    placeholder="Reset Token"
                    className="input-light font-mono"
                  />
                  <div className="grid gap-2 sm:grid-cols-2">
                    <input
                      type="password"
                      required
                      value={newPasswordInput}
                      onChange={(e) => setNewPasswordInput(e.target.value)}
                      placeholder="New Strong Password"
                      className="input-light"
                    />
                    <input
                      type="password"
                      required
                      value={confirmNewPassInput}
                      onChange={(e) => setConfirmNewPassInput(e.target.value)}
                      placeholder="Confirm Password"
                      className="input-light"
                    />
                  </div>
                  <div className="flex gap-2">
                    <button type="submit" disabled={loading} className="btn-primary flex-1">
                      Reset Password
                    </button>
                    <button type="button" onClick={() => setMode('login')} className="btn-secondary">
                      Back
                    </button>
                  </div>
                </form>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default LoginPortal;
