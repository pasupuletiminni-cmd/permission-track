import React from 'react';
import { CheckCircle2, Clock, KeyRound, MessageSquareWarning, XCircle } from 'lucide-react';

export interface StageStep {
  index: number;
  stage_name: string;
  role: string;
  status: string;
  actor_name?: string | null;
  timestamp?: string | null;
  comments?: string;
}

interface StatusStepperProps {
  status: string;
  stages: StageStep[];
  currentStageIndex: number;
  passGenerated?: boolean;
}

const StatusStepper: React.FC<StatusStepperProps> = ({
  status,
  stages,
  currentStageIndex,
  passGenerated = false,
}) => {
  const isApproved = ['APPROVED', 'APPROVED_LOCKED', 'CHECKED_IN', 'CHECKED_OUT', 'CLOSED'].includes(status);
  const isRejected = status === 'REJECTED';

  return (
    <div className="space-y-4">
      <div className="relative space-y-3">
        {/* Initial Submitted Step */}
        <div className="flex items-start gap-3 rounded-xl border border-sky-100 bg-sky-50/60 p-3.5">
          <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-[#0D9488]" />
          <div>
            <p className="text-sm font-semibold text-[#0F172A]">Application Submitted</p>
            <p className="text-xs text-slate-600">
              {status === 'DRAFT' ? 'Saved as draft — awaiting student submission' : 'Submitted into campus workflow'}
            </p>
          </div>
        </div>

        {/* Dynamic Workflow Stages */}
        {stages.map((st, i) => {
          const done = st.status === 'APPROVED';
          const rejected = st.status === 'REJECTED';
          const infoReq = st.status === 'INFO_REQUESTED';
          const active = !done && !rejected && i === currentStageIndex && !isApproved && !isRejected;

          let cardClass = 'border-slate-200 bg-white';
          let icon = <Clock className="mt-0.5 h-5 w-5 shrink-0 text-slate-400" />;
          if (done) {
            cardClass = 'border-teal-200 bg-teal-50/50';
            icon = <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-[#0D9488]" />;
          } else if (rejected) {
            cardClass = 'border-rose-200 bg-rose-50/70';
            icon = <XCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />;
          } else if (infoReq) {
            cardClass = 'border-amber-200 bg-amber-50/70';
            icon = <MessageSquareWarning className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />;
          } else if (active) {
            cardClass = 'border-sky-300 bg-sky-50 shadow-sm';
            icon = <Clock className="mt-0.5 h-5 w-5 shrink-0 text-sky-600 animate-pulse" />;
          }

          return (
            <div key={`${st.stage_name}-${st.index}`} className={`flex items-start gap-3 rounded-xl border p-3.5 ${cardClass}`}>
              {icon}
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm font-semibold text-[#0F172A]">{st.stage_name}</p>
                  <span className="rounded-full bg-white px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-slate-600 border border-slate-200">
                    {st.role} · {st.status}
                  </span>
                </div>
                {st.actor_name && (
                  <p className="mt-1 text-xs text-slate-600">
                    Reviewer: <span className="font-medium text-slate-800">{st.actor_name}</span>
                    {st.timestamp ? ` · ${new Date(st.timestamp).toLocaleString()}` : ''}
                  </p>
                )}
                {st.comments && (
                  <p className="mt-1.5 rounded-lg bg-white/90 px-2.5 py-1.5 text-xs text-slate-700 border border-slate-100">
                    “{st.comments}”
                  </p>
                )}
              </div>
            </div>
          );
        })}

        {/* Final Digital Pass Step */}
        <div
          className={`flex items-start gap-3 rounded-xl border p-3.5 ${
            isApproved || passGenerated
              ? 'border-teal-300 bg-gradient-to-r from-teal-50 to-sky-50'
              : 'border-slate-200 bg-slate-50/60'
          }`}
        >
          <KeyRound
            className={`mt-0.5 h-5 w-5 shrink-0 ${
              isApproved || passGenerated ? 'text-[#0D9488]' : 'text-slate-400'
            }`}
          />
          <div>
            <p className="text-sm font-semibold text-[#0F172A]">
              Final Approval & Digital Pass Generated
            </p>
            <p className="text-xs text-slate-600">
              {isApproved || passGenerated
                ? 'Request APPROVED_LOCKED · Rotating 6-digit HMAC-SHA256 pass active.'
                : 'Generated automatically once all stages approve.'}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};

export default StatusStepper;
