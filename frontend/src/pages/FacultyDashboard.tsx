import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  FileSearch,
  FileText,
  MessageSquareWarning,
  Search,
  Send,
  ShieldAlert,
  XCircle,
} from 'lucide-react';
import apiClient, { getErrorMessage, isAiNotConfiguredError } from '../api/client';
import DashboardCard from '../components/DashboardCard';
import EligibilityBadge from '../components/EligibilityBadge';
import StatusStepper, { StageStep } from '../components/StatusStepper';
import { useAuth } from '../context/AuthContext';

interface StaffRequestItem {
  app_id: string;
  category: string;
  venue: string;
  date: string;
  time_slot: string;
  short_reason: string;
  detailed_description: string;
  additional_info: string;
  status: string;
  locked: boolean;
  current_stage: string;
  current_stage_index: number;
  assigned_role: string | null;
  updated_at: string;
  workflow_stages: StageStep[];
  student?: { full_name?: string; name?: string; registration_number?: string; roll_number?: string; department?: string };
  eligibility?: { attendance_pct: number; eligible: boolean; warning?: string | null };
  documents?: Array<{
    document_id: string;
    filename: string;
    file_hash: string;
    verification_status: string;
    duplicate_warning?: string | null;
  }>;
  digital_pass?: { pass_id: string; status: string } | null;
}

const FacultyDashboard: React.FC = () => {
  const { user } = useAuth();
  const [requests, setRequests] = useState<StaffRequestItem[]>([]);
  const [tab, setTab] = useState<string>('ASSIGNED');
  const [search, setSearch] = useState('');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // Unified inline review state (one-screen experience)
  const [aiLoading, setAiLoading] = useState(false);
  const [aiSummary, setAiSummary] = useState<string | null>(null);
  const [proofReport, setProofReport] = useState<any>(null);
  const [aiNote, setAiNote] = useState<string | null>(null);
  const [comments, setComments] = useState('');
  const [actionLoading, setActionLoading] = useState(false);
  const [confirmReject, setConfirmReject] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  const loadRequests = useCallback(async () => {
    try {
      const res = await apiClient.get<{ requests: StaffRequestItem[] }>('/requests');
      const list = res.data.requests || [];
      setRequests(list);
      setSelectedId((prev) => {
        if (prev && list.some((r) => r.app_id === prev)) return prev;
        const firstAssigned = list.find(
          (r) =>
            r.assigned_role === user?.role &&
            ['SUBMITTED', 'UNDER_REVIEW', 'RESUBMITTED'].includes(r.status)
        );
        return firstAssigned?.app_id || list[0]?.app_id || null;
      });
    } finally {
      setLoading(false);
    }
  }, [user?.role]);

  useEffect(() => {
    loadRequests();
  }, [loadRequests]);

  const assignedToMe = requests.filter(
    (r) =>
      r.assigned_role === user?.role &&
      ['SUBMITTED', 'UNDER_REVIEW', 'RESUBMITTED'].includes(r.status)
  );
  const underReview = requests.filter((r) => r.status === 'UNDER_REVIEW');
  const approved = requests.filter((r) =>
    ['APPROVED', 'APPROVED_LOCKED', 'CHECKED_IN', 'CHECKED_OUT', 'CLOSED'].includes(r.status)
  );
  const rejected = requests.filter((r) => r.status === 'REJECTED');
  const infoNeeded = requests.filter((r) => r.status === 'INFO_REQUESTED');

  const baseList =
    tab === 'ASSIGNED'
      ? assignedToMe
      : tab === 'UNDER_REVIEW'
      ? underReview
      : tab === 'APPROVED'
      ? approved
      : tab === 'REJECTED'
      ? rejected
      : tab === 'INFO'
      ? infoNeeded
      : requests;

  const displayList = baseList.filter((r) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    const sName = (r.student?.full_name || r.student?.name || '').toLowerCase();
    return (
      r.app_id.toLowerCase().includes(q) ||
      sName.includes(q) ||
      r.short_reason.toLowerCase().includes(q) ||
      r.venue.toLowerCase().includes(q)
    );
  });

  const selected = requests.find((r) => r.app_id === selectedId) || displayList[0] || null;

  const runInlineAi = useCallback(async (appId: string, signal?: AbortSignal) => {
    setAiLoading(true);
    setAiSummary(null);
    setProofReport(null);
    setAiNote(null);
    try {
      let errObj: unknown = null;
      try {
        const proofRes = await apiClient.post('/ai/proof-check', { app_id: appId }, { signal });
        setProofReport(proofRes.data);
      } catch (err) {
        if (axios.isCancel(err)) return;
        errObj = err;
      }

      if (signal?.aborted) return;

      try {
        const sumRes = await apiClient.post('/ai/request-summary', { app_id: appId }, { signal });
        setAiSummary(sumRes.data.summary);
      } catch (err) {
        if (axios.isCancel(err)) return;
        if (!errObj) errObj = err;
      }

      if (errObj) {
        setAiNote(
          isAiNotConfiguredError(errObj)
            ? 'AGENTIX AI requires GEMINI_API_KEY in backend/.env. Inspect the document directly below.'
            : getErrorMessage(errObj, 'Unable to load AI review summary.')
        );
      }
    } finally {
      if (!signal?.aborted) setAiLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!selected?.app_id) return;
    setActionError(null);
    setActionSuccess(null);
    setConfirmReject(false);
    const controller = new AbortController();
    runInlineAi(selected.app_id, controller.signal);
    return () => controller.abort();
  }, [selected?.app_id, runInlineAi]);

  const handleDownloadDoc = async (appId: string, docId: string, filename: string) => {
    const resp = await apiClient.get(`/requests/${appId}/documents/${docId}/file`, {
      responseType: 'blob',
    });
    const url = URL.createObjectURL(resp.data);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDocReview = async (appId: string, docId: string, statusVal: string) => {
    await apiClient.post(`/requests/${appId}/documents/${docId}/review`, {
      verification_status: statusVal,
      reviewer_notes: `Reviewed by ${user?.full_name || user?.name}`,
    });
    setActionSuccess(`Document updated to '${statusVal}'.`);
    await loadRequests();
  };

  const handleDecision = async (action: 'APPROVE' | 'FORWARD' | 'REQUEST_INFO' | 'REJECT') => {
    if (!selected) return;
    setActionError(null);
    setActionSuccess(null);
    if ((action === 'REJECT' || action === 'REQUEST_INFO') && !comments.trim()) {
      setActionError(`Written reason/comments are required when selecting ${action}.`);
      return;
    }
    if (action === 'REJECT' && !confirmReject) {
      setConfirmReject(true);
      return;
    }
    setActionLoading(true);
    try {
      const res = await apiClient.post(`/requests/${selected.app_id}/action`, {
        action,
        comments: comments.trim(),
      });
      setComments('');
      setConfirmReject(false);
      setActionSuccess(`Decision '${action}' saved (${res.data.status}).`);
      await loadRequests();
    } catch (err) {
      setActionError(getErrorMessage(err, `Failed to execute ${action}.`));
    } finally {
      setActionLoading(false);
    }
  };

  const canAct =
    selected &&
    !selected.locked &&
    ['SUBMITTED', 'UNDER_REVIEW', 'RESUBMITTED'].includes(selected.status) &&
    selected.assigned_role === user?.role;
  const hasMoreStages =
    selected && (selected.current_stage_index + 1) < (selected.workflow_stages?.length || 0);

  return (
    <div className="space-y-5">
      <div>
        <p className="text-xs font-bold uppercase tracking-wider text-sky-700">
          Unified Faculty / Coordinator Review Cockpit
        </p>
        <h1 className="mt-1 font-display text-2xl font-extrabold text-[#0F172A]">
          One-Screen Review Queue & Decision Console
        </h1>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <DashboardCard title="Pending My Action" value={assignedToMe.length} subtitle="Ready for your review" icon={<FileSearch className="h-5 w-5" />} accent="sky" />
        <DashboardCard title="Under Review" value={underReview.length} subtitle="In progress" icon={<Clock className="h-5 w-5" />} accent="sky" />
        <DashboardCard title="Info Requested" value={infoNeeded.length} subtitle="Awaiting student" icon={<MessageSquareWarning className="h-5 w-5" />} accent="amber" />
        <DashboardCard title="Approved" value={approved.length} subtitle="Pass issued" icon={<CheckCircle2 className="h-5 w-5" />} accent="teal" />
        <DashboardCard title="Rejected" value={rejected.length} subtitle="Closed" icon={<XCircle className="h-5 w-5" />} accent="rose" />
      </div>

      {/* Filter & Search Bar */}
      <div className="glass-card p-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {[
            ['ASSIGNED', `Pending (${assignedToMe.length})`],
            ['UNDER_REVIEW', 'Under Review'],
            ['INFO', 'Info Needed'],
            ['APPROVED', 'Approved'],
            ['REJECTED', 'Rejected'],
            ['ALL', 'All'],
          ].map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                tab === key ? 'bg-sky-600 text-white shadow-xs' : 'bg-sky-50 text-slate-700 hover:bg-sky-100'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="relative w-full sm:w-64">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search ID, student, venue..."
            className="input-light pl-9 py-2 text-xs"
          />
        </div>
      </div>

      {/* Split-Pane Queue + Instant Complete Review */}
      <div className="grid gap-6 lg:grid-cols-12 items-start">
        {/* Left Queue */}
        <div className="lg:col-span-4 space-y-2.5 max-h-[760px] overflow-y-auto pr-1">
          {loading ? (
            <div className="glass-card p-8 text-center text-xs text-slate-500">Loading queue...</div>
          ) : displayList.length === 0 ? (
            <div className="glass-card p-8 text-center text-xs text-slate-500">No applications in this view.</div>
          ) : (
            displayList.map((req) => (
              <button
                key={req.app_id}
                type="button"
                onClick={() => setSelectedId(req.app_id)}
                className={`w-full text-left rounded-2xl border p-4 transition ${
                  selected?.app_id === req.app_id
                    ? 'border-sky-400 bg-sky-50 shadow-sm'
                    : 'border-sky-100 bg-white hover:border-sky-200'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-bold text-sky-700">{req.app_id}</span>
                  <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-bold text-slate-700 border border-sky-100">
                    {req.status}
                  </span>
                </div>
                <p className="mt-1 text-sm font-bold text-[#0F172A]">{req.short_reason}</p>
                <p className="mt-0.5 text-xs text-slate-600">
                  {req.student?.full_name || req.student?.name} · {req.eligibility?.attendance_pct?.toFixed(0)}% Att.
                </p>
              </button>
            ))
          )}
        </div>

        {/* Right Complete Review Panel */}
        <div className="lg:col-span-8 glass-card p-6 space-y-5">
          {!selected ? (
            <p className="py-16 text-center text-sm text-slate-500">
              Select an application from the left queue to review and decide immediately.
            </p>
          ) : (
            <>
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-sky-100 pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-sky-700">{selected.app_id}</span>
                    <span className="text-xs font-semibold text-slate-500">· {selected.category}</span>
                  </div>
                  <h2 className="mt-1 font-display text-xl font-extrabold text-[#0F172A]">
                    {selected.short_reason}
                  </h2>
                  <p className="mt-1 text-xs text-slate-600">
                    {selected.student?.full_name || selected.student?.name} ({selected.student?.registration_number || selected.student?.roll_number}) · {selected.venue} · {selected.date} ({selected.time_slot})
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  {selected.eligibility && (
                    <EligibilityBadge
                      percentage={selected.eligibility.attendance_pct}
                      eligible={selected.eligibility.eligible}
                    />
                  )}
                  <Link
                    to={`/review/${selected.app_id}`}
                    className="btn-secondary text-xs py-1.5 px-2.5"
                    title="Open standalone review view"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </div>

              {actionError && (
                <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs font-medium text-rose-800">
                  {actionError}
                </div>
              )}
              {actionSuccess && (
                <div className="rounded-xl border border-teal-200 bg-teal-50 p-3 text-xs font-semibold text-teal-900">
                  {actionSuccess}
                </div>
              )}

              <div className="rounded-xl bg-slate-50 p-4 text-xs text-slate-700 border border-slate-100">
                <p className="font-bold uppercase text-slate-500 mb-1">Student Justification</p>
                <p className="text-sm">{selected.detailed_description}</p>
                {selected.additional_info && (
                  <p className="mt-1.5"><strong>Additional Info:</strong> {selected.additional_info}</p>
                )}
              </div>

              {/* Embedded AGENTIX AI Summary & Proof Consistency */}
              <div className="rounded-2xl border border-sky-200 bg-sky-50/60 p-4 space-y-2.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-[#0F172A] flex items-center gap-1.5">
                    <Bot className="h-4 w-4 text-sky-600" />
                    AGENTIX AI Review & Proof-Consistency Brief
                  </span>
                  {aiLoading && <span className="text-sky-700 font-semibold">Analyzing...</span>}
                </div>
                {aiNote && <p className="text-amber-800">{aiNote}</p>}
                {aiSummary && <p className="rounded-xl bg-white p-3 border border-sky-100 text-slate-700">{aiSummary}</p>}
                {proofReport && (
                  <div className="rounded-xl bg-white p-3 border border-sky-100 space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-[#0F172A]">Consistency Signal:</span>
                      <span className="font-bold text-sky-800">{proofReport.review_risk} Priority</span>
                    </div>
                    <p className="text-slate-600">{proofReport.summary}</p>
                    {proofReport.mismatch_warnings?.length > 0 && (
                      <p className="text-amber-800 font-medium">
                        Warnings: {proofReport.mismatch_warnings.join(' · ')}
                      </p>
                    )}
                    <p className="text-[11px] text-slate-400 flex items-center gap-1">
                      <ShieldAlert className="h-3 w-3" /> {proofReport.disclaimer}
                    </p>
                  </div>
                )}
              </div>

              {/* Documents */}
              <div className="space-y-2">
                <p className="text-xs font-bold uppercase text-slate-500">Supporting Documents</p>
                {selected.documents && selected.documents.length > 0 ? (
                  selected.documents.map((doc) => (
                    <div key={doc.document_id} className="rounded-xl border border-sky-100 bg-white p-3 text-xs space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <FileText className="h-4 w-4 text-sky-600" />
                          <span className="font-bold text-[#0F172A]">{doc.filename}</span>
                          <span className="text-slate-400 font-mono">({doc.file_hash.slice(0, 12)}...)</span>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleDownloadDoc(selected.app_id, doc.document_id, doc.filename)}
                          className="btn-secondary py-1 px-2.5 text-[11px]"
                        >
                          <Download className="h-3 w-3" /> Inspect File
                        </button>
                      </div>
                      {doc.duplicate_warning && (
                        <p className="text-amber-800 font-semibold flex items-center gap-1">
                          <AlertTriangle className="h-3.5 w-3.5" /> {doc.duplicate_warning}
                        </p>
                      )}
                      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-sky-50 pt-2">
                        <span>Status: <strong>{doc.verification_status}</strong></span>
                        <div className="flex gap-1.5">
                          <button type="button" onClick={() => handleDocReview(selected.app_id, doc.document_id, 'Verified by Reviewer')} className="rounded-md bg-teal-50 px-2 py-0.5 text-[#0D9488] font-semibold border border-teal-200">Verify</button>
                          <button type="button" onClick={() => handleDocReview(selected.app_id, doc.document_id, 'Additional Verification Required')} className="rounded-md bg-amber-50 px-2 py-0.5 text-amber-800 font-semibold border border-amber-200">Flag</button>
                          <button type="button" onClick={() => handleDocReview(selected.app_id, doc.document_id, 'Rejected by Reviewer')} className="rounded-md bg-rose-50 px-2 py-0.5 text-rose-700 font-semibold border border-rose-200">Reject Doc</button>
                        </div>
                      </div>
                    </div>
                  ))
                ) : (
                  <p className="text-xs text-slate-500">No documents attached.</p>
                )}
              </div>

              {/* Decision Controls right on the dashboard */}
              {canAct ? (
                <div className="space-y-3 border-t border-sky-100 pt-4">
                  <textarea
                    rows={2}
                    value={comments}
                    onChange={(e) => {
                      setComments(e.target.value);
                      setConfirmReject(false);
                    }}
                    placeholder="Reviewer comments (mandatory for Reject or Request Info)..."
                    className="input-light text-xs"
                  />
                  {confirmReject && (
                    <div className="rounded-xl border border-rose-300 bg-rose-50 p-3 text-xs font-semibold text-rose-900">
                      Confirm rejection? Click <strong>Confirm Reject</strong> below to lock this request permanently.
                    </div>
                  )}
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={actionLoading || !(selected.eligibility?.eligible ?? true)}
                      onClick={() => handleDecision('APPROVE')}
                      className="btn-teal text-xs"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      {hasMoreStages ? 'Approve & Advance' : 'Final Approve'}
                    </button>
                    {hasMoreStages && (
                      <button
                        type="button"
                        disabled={actionLoading || !(selected.eligibility?.eligible ?? true)}
                        onClick={() => handleDecision('FORWARD')}
                        className="btn-primary text-xs"
                      >
                        <Send className="h-4 w-4" /> Forward
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={actionLoading}
                      onClick={() => handleDecision('REQUEST_INFO')}
                      className="btn-secondary text-xs border-amber-200 bg-amber-50 text-amber-800"
                    >
                      <MessageSquareWarning className="h-4 w-4" /> Request Info
                    </button>
                    <button
                      type="button"
                      disabled={actionLoading}
                      onClick={() => handleDecision('REJECT')}
                      className="btn-secondary text-xs border-rose-200 bg-rose-50 text-rose-700"
                    >
                      <XCircle className="h-4 w-4" /> {confirmReject ? 'Confirm Reject' : 'Reject'}
                    </button>
                  </div>
                </div>
              ) : (
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
                  {selected.locked
                    ? `Request finalized (${selected.status}).`
                    : `Assigned to '${selected.assigned_role || 'None'}' at stage '${selected.current_stage}'.`}
                </div>
              )}

              <StatusStepper
                status={selected.status}
                stages={selected.workflow_stages || []}
                currentStageIndex={selected.current_stage_index || 0}
                passGenerated={Boolean(selected.digital_pass)}
              />
            </>
          )}
        </div>
      </div>
    </div>
  );
};

export default FacultyDashboard;
