import React from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Bot,
  CalendarCheck,
  CheckCircle2,
  FileCheck2,
  GitBranch,
  GraduationCap,
  KeyRound,
  Lock,
  ShieldCheck,
  Sparkles,
  UserCheck,
  Users,
} from 'lucide-react';
import { useAuth, getDefaultHomeForRole } from '../context/AuthContext';

const LandingPage: React.FC = () => {
  const { user } = useAuth();

  return (
    <div className="min-h-screen bg-white text-[#0F172A]">
      {/* Top Navigation */}
      <nav className="sticky top-0 z-30 border-b border-sky-100 bg-white/90 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-2 px-3 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-2 min-w-0">
            <div className="flex h-9 w-9 sm:h-10 sm:w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-sky-500 to-blue-600 text-white shadow-sm">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <span className="font-display text-base sm:text-lg font-bold text-[#0F172A] truncate block">
                Permission Track
              </span>
              <p className="hidden sm:block text-[11px] font-medium text-sky-700">AGENTIX 2K26</p>
            </div>
          </Link>

          <div className="hidden md:flex items-center gap-7 text-sm font-medium text-slate-600">
            <a href="#features" className="hover:text-sky-700 transition">Features</a>
            <a href="#how-it-works" className="hover:text-sky-700 transition">How It Works</a>
            <a href="#security" className="hover:text-sky-700 transition">Security & AI</a>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {user ? (
              <Link to={getDefaultHomeForRole(user.role)} className="btn-primary px-3 py-2 text-xs sm:px-4 sm:py-2.5 sm:text-sm">
                Dashboard
                <ArrowRight className="h-4 w-4" />
              </Link>
            ) : (
              <>
                <Link to="/login/verifier" className="btn-secondary hidden sm:inline-flex">
                  Guard / Verifier
                </Link>
                <Link to="/login/student" className="btn-primary px-3 py-2 text-xs sm:px-4 sm:py-2.5 sm:text-sm">
                  Sign In
                </Link>
              </>
            )}
          </div>
        </div>
      </nav>

      {/* Hero Section — Crisp White & Light Blue (Preview card removed per user request) */}
      <section className="sky-gradient-hero border-b border-sky-100">
        <div className="mx-auto max-w-5xl px-4 py-16 sm:px-6 lg:px-8 lg:py-24 text-center">
          <div className="inline-flex items-center gap-2 rounded-full border border-sky-200 bg-white px-4 py-1.5 text-xs font-semibold text-sky-800 shadow-xs">
            <Sparkles className="h-3.5 w-3.5 text-sky-600" />
            <span>Every Permission. Every Approval. Every Record. Verified.</span>
          </div>

          <h1 className="mt-6 font-display text-4xl font-extrabold tracking-tight text-[#0F172A] sm:text-5xl lg:text-[56px] lg:leading-[1.1]">
            A Smarter Way to Manage{' '}
            <span className="bg-gradient-to-r from-sky-600 to-blue-600 bg-clip-text text-transparent">
              Campus Permissions.
            </span>
          </h1>

          <p className="mx-auto mt-5 max-w-2xl text-base sm:text-lg leading-relaxed text-slate-600">
            Replace paper permission slips and fragmented messaging approvals with an intelligent,
            attendance-aware campus governance platform featuring SHA-256 document verification,
            AGENTIX AI assistance, configurable multi-level workflows, signed QR codes, and rotating 6-digit passes.
          </p>

          {/* Dedicated Portal Login & Sign-Up Buttons */}
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <Link to="/login/student" className="btn-primary px-5 py-3 text-sm">
              <GraduationCap className="h-4 w-4" />
              Student Login / Sign Up
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link to="/login/faculty" className="btn-secondary px-5 py-3 text-sm bg-white border-sky-200">
              <UserCheck className="h-4 w-4 text-sky-600" />
              Faculty / Coordinator
            </Link>
            <Link to="/login/hod_admin" className="btn-teal px-5 py-3 text-sm">
              <Users className="h-4 w-4" />
              HOD / Admin
            </Link>
            <Link to="/login/verifier" className="btn-secondary px-4 py-3 text-sm bg-white border-sky-200">
              <KeyRound className="h-4 w-4 text-[#0D9488]" />
              Guard Verifier
            </Link>
          </div>

          <div className="mt-8 flex flex-wrap items-center justify-center gap-6 text-xs font-medium text-slate-500">
            <span className="flex items-center gap-1.5">
              <CheckCircle2 className="h-4 w-4 text-[#0D9488]" />
              Mandatory 75% Attendance Gatekeeper
            </span>
            <span className="flex items-center gap-1.5">
              <CheckCircle2 className="h-4 w-4 text-[#0D9488]" />
              Signed QR + RFC 6238 Rotating 6-Digit Passes
            </span>
            <span className="flex items-center gap-1.5">
              <CheckCircle2 className="h-4 w-4 text-[#0D9488]" />
              Tamper-Evident Audit Chain
            </span>
          </div>
        </div>
      </section>

      {/* Feature Highlights */}
      <section id="features" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="text-center max-w-2xl mx-auto">
          <span className="text-xs font-bold uppercase tracking-widest text-sky-600">
            Platform Capabilities
          </span>
          <h2 className="mt-2 font-display text-3xl font-bold text-[#0F172A]">
            Built for Real Campus Governance
          </h2>
          <p className="mt-3 text-sm sm:text-base text-slate-600">
            Every permission request flows through strict attendance checks, document deduplication,
            and role-verified approvals.
          </p>
        </div>

        <div className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {[
            {
              icon: <CalendarCheck className="h-5 w-5" />,
              title: '75% Attendance Gatekeeper',
              desc: 'Verified attendance is evaluated on the backend at submission and before every approval. Below 75% automatically blocks routine permissions.',
            },
            {
              icon: <FileCheck2 className="h-5 w-5" />,
              title: 'No Fake Letters — SHA-256 Check',
              desc: 'PDF and image proofs are hashed on upload to detect reused attachments across applications and flag them for human verification.',
            },
            {
              icon: <Bot className="h-5 w-5" />,
              title: 'AGENTIX AI Assistant',
              desc: 'Real Google Gemini integration for one-prompt Smart-Fill on the dashboard and Proof-Consistency insights for faculty reviewers.',
            },
            {
              icon: <GitBranch className="h-5 w-5" />,
              title: 'Multi-Level Workflow Engine',
              desc: 'Configurable Finite State Machine stages per permission category with Approve, Forward, Request Info, and Reject transitions.',
            },
            {
              icon: <KeyRound className="h-5 w-5" />,
              title: 'Signed QR & Rotating 6-Digit Pass',
              desc: 'Approved requests issue a backend-generated QR code and 30-second HMAC-SHA256 TOTP pass verified instantly by Campus Guards.',
            },
            {
              icon: <Lock className="h-5 w-5" />,
              title: 'Tamper-Evident Audit Chain',
              desc: 'Every submission, document upload, approval, and pass verification links via SHA-256 hashes verifiable from the Admin console.',
            },
          ].map((feat) => (
            <div key={feat.title} className="glass-card p-6 hover:-translate-y-0.5 hover:border-sky-200">
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-sky-50 text-sky-600 border border-sky-100">
                {feat.icon}
              </div>
              <h3 className="mt-4 font-display text-lg font-bold text-[#0F172A]">{feat.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">{feat.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* How the System Works */}
      <section id="how-it-works" className="border-y border-sky-100 bg-sky-50/50 py-16">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-2xl mx-auto">
            <span className="text-xs font-bold uppercase tracking-widest text-sky-600">
              Low-Click Lifecycle
            </span>
            <h2 className="mt-2 font-display text-3xl font-bold text-[#0F172A]">
              How Permission Track Works
            </h2>
          </div>

          <div className="mt-12 grid gap-6 md:grid-cols-4">
            {[
              {
                step: '01',
                title: 'Describe & Smart-Fill',
                desc: 'Describe your permission on the Student Dashboard; AGENTIX populates the form and backend checks ≥ 75% attendance.',
              },
              {
                step: '02',
                title: 'Upload & Verify Hash',
                desc: 'Attach proof inside the same form; SHA-256 screens duplicates and pypdf extracts text for reviewers.',
              },
              {
                step: '03',
                title: 'One-Screen Faculty Review',
                desc: 'Coordinators and HODs inspect attendance, proof, and AI summary in one split-pane queue.',
              },
              {
                step: '04',
                title: 'Instant QR Scan & TOTP',
                desc: 'QR pass appears automatically on Student Dashboard and verifies in one scan at the Guard terminal.',
              },
            ].map((item) => (
              <div key={item.step} className="rounded-2xl border border-sky-200 bg-white p-6 shadow-xs">
                <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-sky-600 font-mono text-xs font-bold text-white">
                  {item.step}
                </span>
                <h3 className="mt-4 font-display text-base font-bold text-[#0F172A]">{item.title}</h3>
                <p className="mt-2 text-sm text-slate-600 leading-relaxed">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Footer & Portal Quick Links */}
      <footer id="security" className="bg-white py-12">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 flex flex-col md:flex-row items-center justify-between gap-6 border-t border-sky-100 pt-8">
          <div>
            <p className="font-display text-base font-bold text-[#0F172A]">
              Permission Track · AGENTIX 2K26
            </p>
            <p className="text-xs text-slate-500 mt-1">
              Every Permission. Every Approval. Every Record. Verified.
            </p>
          </div>
          <div className="flex flex-wrap gap-3 text-xs font-semibold">
            <Link to="/login/student" className="text-sky-700 hover:underline">Student Portal</Link>
            <span className="text-slate-300">·</span>
            <Link to="/login/faculty" className="text-sky-700 hover:underline">Faculty Portal</Link>
            <span className="text-slate-300">·</span>
            <Link to="/login/hod_admin" className="text-sky-700 hover:underline">HOD / Admin Portal</Link>
            <span className="text-slate-300">·</span>
            <Link to="/login/verifier" className="text-teal-700 hover:underline">Guard / Verifier Portal</Link>
          </div>
        </div>
      </footer>
    </div>
  );
};

export default LandingPage;
