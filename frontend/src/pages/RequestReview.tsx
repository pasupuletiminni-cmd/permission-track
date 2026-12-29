import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  Ban,
  Bot,
  CheckCircle2,
  Download,
  FileText,
  MessageSquareWarning,
  Send,
  ShieldAlert,
  XCircle,
} from 'lucide-react';
import axios from 'axios';
import apiClient, { getErrorMessage, isAiNotConfiguredError } from '../api/client';
import EligibilityBadge from '../components/EligibilityBadge';
import StatusStepper, { StageStep } from '../components/StatusStepper';
import { useAuth } from '../context/AuthContext';

interface ProofReport {
  summary: string;
  review_risk: 'Low' | 'Medium' | 'High';
  risk_label: string;
  matches: Record<string, boolean | null>;
  mismatch_warnings: string[];
  missing_information: string[];
  suggested_questions: string[];
  ocr_status: string;
  mode: string;
  disclaimer: string;
}

const RequestReview: React.FC = () => {
  const { appId } = useParams<{ appId: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();

  const [detail, setDetail] = useState<any>(null);
  const [proofReport, setProofReport] = useState<ProofReport | null>(null);
  const [aiSummary, setAiSummary] = useState<string | null>(null);
  const [aiConfigNote, setAiConfigNote] = useState<string | null>(null);
  const [comments, setComments] = useState('');
  const [loading, setLoading] = useState(true);
  const [aiLoading, setAiLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const loadDetail = useCallback(async () => {
    if (!appId) return;
    try {
      const res = await apiClient.get(`/requests/${appId}`);
      setDetail(res.data);
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to load application details.'));
    } finally {
      setLoading(false);
    }
  }, [appId]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const runAiAnalysis = useCallback(async (signal?: AbortSignal) => {
    if (!appId) return;
    setAiLoading(true);
    setAiConfigNote(null);
    try {
      // Run sequentially with AbortSignal so StrictMode unmount cancels cleanly and avoids concurrent LLM 503 spikes
      let firstErr: unknown = null;
      try {
        const proofRes = await apiClient.post<ProofReport>(
          '/ai/proof-check',
          { app_id: appId },
          { signal }
        );
        setProofReport(proofRes.data);
      } catch (err) {
        if (axios.isCancel(err)) return;
        firstErr = err;
      }

      if (signal?.aborted) return;

      try {
        const sumRes = await apiClient.post(
          '/ai/request-summary',
          { app_id: appId },
          { signal }
        );
        setAiSummary(sumRes.data.summary);
      } catch (err) {
        if (axios.isCancel(err)) return;
        if (!firstErr) firstErr = err;
      }

      if (firstErr) {
        if (isAiNotConfiguredError(firstErr)) {
          setAiConfigNote(
            'AGENTIX live AI comparison requires GEMINI_API_KEY or GROQ_API_KEY in backend/.env. Inspect the uploaded document directly using the download button.'
          );
        } else {
          setAiConfigNote(getErrorMessage(firstErr, 'Unable to run AGENTIX proof analysis.'));
        }
      }
    } finally {
      if (!signal?.aborted) {
        setAiLoading(false);
      }
    }
  }, [appId]);

  useEffect(() => {
    if (!detail?.app_id) return;
    const controller = new AbortController();
    runAiAnalysis(controller.signal);
    return () => controller.abort();
  }, [detail?.app_id, runAiAnalysis]);

  const handleDownloadDoc = async (docId: string, filename: string) => {
    try {
      const resp = await apiClient.get(`/requests/${appId}/documents/${docId}/file`, {
        responseType: 'blob',
      });
      const url = URL.createObjectURL(resp.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      setError('Could not download supporting document.');
    }
  };

  const handleDocReview = async (docId: string, verificationStatus: string) => {
    try {
      await apiClient.post(`/requests/${appId}/documents/${docId}/review`, {
        verification_status: verificationStatus,
        reviewer_notes: `Reviewed by ${user?.full_name || user?.name}`,
      });
      await loadDetail();
      setSuccessMsg(`Document marked as '${verificationStatus}'.`);
    } catch (err) {
      setError(getErrorMessage(err, 'Unable to update document status.'));
    }
  };

  const handleAction = async (action: 'APPROVE' | 'FORWARD' | 'REQUEST_INFO' | 'REJECT') => {
    if (!appId) return;
    setError(null);
    setSuccessMsg(null);
    if ((action === 'REJECT' || action === 'REQUEST_INFO') && !comments.trim()) {
      setError(`Written comments/reason are mandatory when selecting ${action}.`);
      return;
    }

    setActionLoading(true);
    try {
      const res = await apiClient.post(`/requests/${appId}/action`, {
        action,
        comments: comments.trim(),
      });
      setDetail(res.data);
      setComments('');
      setSuccessMsg(`Action '${action}' executed successfully. Current status: ${res.data.status}.`);
    } catch (err) {
      setError(getErrorMessage(err, `Failed to execute ${action}.`));
    } finally {
      setActionLoading(false);
    }
  };

  const handleRevokePass = async () => {
    if (!appId) return;
    setError(null);
    setSuccessMsg(null);
    try {
      await apiClient.post(`/pass/${appId}/revoke`);
      await loadDetail();
      setSuccessMsg(`Digital pass for ${appId} has been REVOKED.`);
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to revoke pass.'));
    }
  };

  if (loading) {
    return <div className="glass-card p-10 text-center text-sm text-slate-500">Loading review workspace...</div>;
  }

  if (!detail) {
    return <div className="glass-card p-10 text-center text-sm text-rose-700">{error || 'Application not found.'}</div>;
  }

  const canAct =
    !detail.locked &&
    ['SUBMITTED', 'UNDER_REVIEW', 'RESUBMITTED'].includes(detail.status) &&
    detail.assigned_role === user?.role;
  const hasMoreStages = (detail.current_stage_index + 1) < (detail.workflow_stages?.length || 0);
  const canRevoke =
    ['hod', 'admin'].includes(user?.role || '') &&
    detail.digital_pass &&
    detail.digital_pass.status !== 'REVOKED';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button type="button" onClick={() => navigate(-1)} className="btn-secondary text-xs bg-white">
          <ArrowLeft className="h-4 w-4" />
          Back to Queue
        </button>

        <div className="flex items-center gap-2">
          {canRevoke && (
            <button
              type="button"
              onClick={handleRevokePass}
              className="btn-secondary text-xs border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100"
            >
              <Ban className="h-3.5 w-3.5" />
              Revoke Digital Pass
            </button>
          )}
          <span className="rounded-full border border-sky-200 bg-sky-50 px-3.5 py-1 text-xs font-bold text-sky-800">
            {detail.app_id} · {detail.status}
          </span>
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-xs font-medium text-rose-800">
          <AlertTriangle className="h-4 w-4 shrink-0 text-rose-600 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {successMsg && (
        <div className="flex items-start gap-2 rounded-2xl border border-teal-200 bg-teal-50 p-4 text-xs font-medium text-teal-900">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-[#0D9488] mt-0.5" />
          <span>{successMsg}</span>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-7 space-y-6">
          <div className="glass-card p-6 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-sky-100 pb-4">
              <div>
                <p className="text-xs font-bold uppercase text-sky-700">{detail.category}</p>
                <h1 className="mt-1 font-display text-xl font-extrabold text-[#0F172A]">
                  {detail.short_reason}
                </h1>
                <p className="mt-1 text-xs text-slate-600">
                  {detail.venue} · {detail.date} ({detail.time_slot})
                </p>
              </div>
              {detail.eligibility && (
                <EligibilityBadge
                  percentage={detail.eligibility.attendance_pct}
                  eligible={detail.eligibility.eligible}
                />
              )}
            </div>

            <div className="grid gap-3 sm:grid-cols-3 text-xs">
              <div className="rounded-xl bg-sky-50/70 p-3 border border-sky-100">
                <p className="text-slate-500 font-semibold">Student Name</p>
                <p className="mt-0.5 font-bold text-[#0F172A]">{detail.student?.full_name || detail.student?.name}</p>
              </div>
              <div className="rounded-xl bg-sky-50/70 p-3 border border-sky-100">
                <p className="text-slate-500 font-semibold">Registration No</p>
                <p className="mt-0.5 font-bold text-[#0F172A]">{detail.student?.registration_number || detail.student?.roll_number}</p>
              </div>
              <div className="rounded-xl bg-sky-50/70 p-3 border border-sky-100">
                <p className="text-slate-500 font-semibold">Department</p>
                <p className="mt-0.5 font-bold text-[#0F172A]">{detail.student?.department}</p>
              </div>
            </div>

            {detail.eligibility && !detail.eligibility.eligible && (
              <EligibilityBadge
                percentage={detail.eligibility.attendance_pct}
                eligible={false}
                warning={detail.eligibility.warning}
                showBanner
              />
            )}

            <div className="rounded-xl bg-slate-50 p-4 text-sm text-slate-700 border border-slate-100">
              <p className="text-xs font-bold uppercase text-slate-500 mb-1">Detailed Description</p>
              <p>{detail.detailed_description}</p>
              {detail.additional_info && (
                <p className="mt-2 text-xs text-slate-600">
                  <strong>Additional Info:</strong> {detail.additional_info}
                </p>
              )}
            </div>
          </div>

          {/* Supporting Documents */}
          <div className="glass-card p-6 space-y-4">
            <h2 className="font-display text-base font-bold text-[#0F172A]">
              Supporting Document Verification
            </h2>

            {detail.documents?.length === 0 ? (
              <p className="text-xs text-slate-500">No supporting documents attached.</p>
            ) : (
              detail.documents?.map((doc: any) => (
                <div key={doc.document_id} className="rounded-2xl border border-sky-100 bg-sky-50/40 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <FileText className="h-5 w-5 text-sky-600" />
                      <div>
                        <p className="text-sm font-bold text-[#0F172A]">{doc.filename}</p>
                        <p className="font-mono text-[11px] text-slate-500">SHA-256: {doc.file_hash}</p>
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => handleDownloadDoc(doc.document_id, doc.filename)}
                      className="btn-secondary text-xs py-1.5 px-3 bg-white"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download / Inspect
                    </button>
                  </div>

                  {doc.duplicate_warning && (
                    <div className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs font-medium text-amber-900">
                      <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 mt-0.5" />
                      <span>{doc.duplicate_warning}</span>
                    </div>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-sky-100 text-xs">
                    <span className="font-semibold text-slate-700">
                      Status: <span className="text-sky-800">{doc.verification_status}</span>
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      <button
                        type="button"
                        onClick={() => handleDocReview(doc.document_id, 'Verified by Reviewer')}
                        className="rounded-lg bg-teal-50 border border-teal-200 px-2.5 py-1 font-semibold text-[#0D9488] hover:bg-teal-100"
                      >
                        Verify Proof
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDocReview(doc.document_id, 'Additional Verification Required')}
                        className="rounded-lg bg-amber-50 border border-amber-200 px-2.5 py-1 font-semibold text-amber-800 hover:bg-amber-100"
                      >
                        Flag Check
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDocReview(doc.document_id, 'Rejected by Reviewer')}
                        className="rounded-lg bg-rose-50 border border-rose-200 px-2.5 py-1 font-semibold text-rose-700 hover:bg-rose-100"
                      >
                        Reject Proof
                      </button>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>

          {/* Reviewer Action Panel */}
          <div className="glass-card p-6 space-y-4">
            <h2 className="font-display text-base font-bold text-[#0F172A]">
              Reviewer Decision Actions
            </h2>

            {!canAct ? (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600">
                {detail.locked
                  ? `This application is finalized (${detail.status}) and locked against further workflow edits.`
                  : `Currently assigned to role '${detail.assigned_role || 'None'}' at stage '${detail.current_stage}'. Only the currently assigned approver can act.`}
              </div>
            ) : (
              <>
                <textarea
                  rows={3}
                  value={comments}
                  onChange={(e) => setComments(e.target.value)}
                  placeholder="Enter reviewer remarks (mandatory for Reject or Request Info)..."
                  className="input-light"
                />

                <div className="flex flex-wrap gap-2.5">
                  <button
                    type="button"
                    disabled={actionLoading || !(detail.eligibility?.eligible ?? true)}
                    onClick={() => handleAction('APPROVE')}
                    className="btn-teal"
                  >
                    <CheckCircle2 className="h-4 w-4" />
                    {hasMoreStages ? 'Approve & Advance' : 'Final Approve & Lock'}
                  </button>

                  {hasMoreStages && (
                    <button
                      type="button"
                      disabled={actionLoading || !(detail.eligibility?.eligible ?? true)}
                      onClick={() => handleAction('FORWARD')}
                      className="btn-primary"
                    >
                      <Send className="h-4 w-4" />
                      Forward to Next Stage
                    </button>
                  )}

                  <button
                    type="button"
                    disabled={actionLoading}
                    onClick={() => handleAction('REQUEST_INFO')}
                    className="btn-secondary border-amber-200 bg-amber-50 text-amber-800 hover:bg-amber-100"
                  >
                    <MessageSquareWarning className="h-4 w-4" />
                    Request Information
                  </button>

                  <button
                    type="button"
                    disabled={actionLoading}
                    onClick={() => handleAction('REJECT')}
                    className="btn-secondary border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100"
                  >
                    <XCircle className="h-4 w-4" />
                    Reject
                  </button>
                </div>
              </>
            )}
          </div>
        </div>

        {/* Right Column: AGENTIX Proof-Consistency Report & Approval History */}
        <div className="lg:col-span-5 space-y-6">
          <div className="rounded-3xl border border-sky-200 bg-gradient-to-b from-sky-50/90 to-white p-6 shadow-soft space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-sky-600 text-white">
                  <Bot className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="font-display text-base font-bold text-[#0F172A]">
                    AGENTIX Proof-Consistency Report
                  </h2>
                  <p className="text-[11px] text-slate-600">
                    Review-priority signal only — never replaces human judgment.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => runAiAnalysis()}
                disabled={aiLoading}
                className="btn-secondary text-xs py-1.5 px-3 bg-white"
              >
                {aiLoading ? 'Checking...' : 'Re-Check'}
              </button>
            </div>

            {aiConfigNote && (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900">
                {aiConfigNote}
              </div>
            )}

            {aiSummary && (
              <div className="rounded-2xl border border-sky-100 bg-white p-4 text-xs text-slate-700 leading-relaxed">
                <p className="font-bold text-[#0F172A] mb-1">AI Request Summary</p>
                {aiSummary}
              </div>
            )}

            {proofReport && (
              <div className="space-y-3 text-xs">
                <div className="flex items-center justify-between rounded-xl bg-white p-3 border border-sky-100">
                  <span className="font-semibold text-slate-600">Review Priority Signal</span>
                  <span
                    className={`rounded-full px-3 py-1 font-bold ${
                      proofReport.review_risk === 'Low'
                        ? 'bg-teal-50 text-[#0D9488] border border-teal-200'
                        : proofReport.review_risk === 'Medium'
                        ? 'bg-amber-50 text-amber-800 border border-amber-200'
                        : 'bg-rose-50 text-rose-700 border border-rose-200'
                    }`}
                  >
                    {proofReport.review_risk} Priority
                  </span>
                </div>

                <div className="rounded-xl bg-white p-3.5 border border-sky-100 space-y-2">
                  <p className="font-bold text-[#0F172A]">Consistency Summary</p>
                  <p className="text-slate-600 leading-relaxed">{proofReport.summary}</p>
                  <p className="text-[11px] text-sky-700">{proofReport.ocr_status}</p>
                </div>

                {proofReport.mismatch_warnings.length > 0 && (
                  <div className="rounded-xl bg-amber-50 p-3.5 border border-amber-200 text-amber-900 space-y-1">
                    <p className="font-bold">Mismatch / Review Warnings</p>
                    <ul className="list-disc pl-4 space-y-1">
                      {proofReport.mismatch_warnings.map((w) => (
                        <li key={w}>{w}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {proofReport.suggested_questions.length > 0 && (
                  <div className="rounded-xl bg-white p-3.5 border border-sky-100 space-y-1">
                    <p className="font-bold text-[#0F172A]">Suggested Verification Questions</p>
                    <ul className="list-disc pl-4 text-slate-600 space-y-1">
                      {proofReport.suggested_questions.map((q) => (
                        <li key={q}>{q}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="flex items-center gap-2 text-[11px] text-slate-500">
                  <ShieldAlert className="h-3.5 w-3.5 text-sky-600 shrink-0" />
                  <span>{proofReport.disclaimer}</span>
                </div>
              </div>
            )}
          </div>

          <div className="glass-card p-6">
            <h2 className="font-display text-base font-bold text-[#0F172A] mb-3">
              Workflow Stage History
            </h2>
            <StatusStepper
              status={detail.status}
              stages={(detail.workflow_stages || []) as StageStep[]}
              currentStageIndex={detail.current_stage_index || 0}
              passGenerated={Boolean(detail.digital_pass)}
            />
          </div>
        </div>
      </div>
    </div>
  );
};

export default RequestReview;
