import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle, FileText, KeyRound, Lock, RefreshCw, Send } from 'lucide-react';
import apiClient, { getErrorMessage } from '../api/client';
import DocumentUpload, { UploadedDoc } from '../components/DocumentUpload';
import StatusStepper, { StageStep } from '../components/StatusStepper';
import TotpPassCard from '../components/TotpPassCard';

interface RequestRecord {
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
  workflow_stages: StageStep[];
  documents: UploadedDoc[];
  digital_pass?: { pass_id: string; status: string } | null;
}

const APPROVED_STATUSES = ['APPROVED', 'APPROVED_LOCKED', 'CHECKED_IN', 'CHECKED_OUT', 'CLOSED'];

const StudentRequests: React.FC = () => {
  const [searchParams] = useSearchParams();
  const [requests, setRequests] = useState<RequestRecord[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(searchParams.get('app'));
  const [filter, setFilter] = useState<string>(searchParams.get('pass') ? 'APPROVED' : 'ALL');
  const [resubmitInfo, setResubmitInfo] = useState('');
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadRequests = useCallback(async () => {
    try {
      const res = await apiClient.get<{ requests: RequestRecord[] }>('/requests/me');
      const list = res.data.requests || [];
      setRequests(list);
      if (!selectedId && list.length > 0) {
        const preferred =
          searchParams.get('pass')
            ? list.find((r) => APPROVED_STATUSES.includes(r.status)) || list[0]
            : list[0];
        setSelectedId(preferred.app_id);
      }
    } finally {
      setLoading(false);
    }
  }, [selectedId, searchParams]);

  useEffect(() => {
    loadRequests();
  }, [loadRequests]);

  const filtered =
    filter === 'ALL'
      ? requests
      : filter === 'APPROVED'
      ? requests.filter((r) => APPROVED_STATUSES.includes(r.status))
      : requests.filter((r) => r.status === filter);
  const selected = requests.find((r) => r.app_id === selectedId) || filtered[0] || null;

  const handleAction = async (action: 'SUBMIT' | 'RESUBMIT' | 'CANCEL') => {
    if (!selected) return;
    setError(null);
    setActionMsg(null);
    try {
      if (action === 'RESUBMIT' && resubmitInfo.trim()) {
        await apiClient.put(`/requests/${selected.app_id}`, {
          additional_info: resubmitInfo.trim(),
        });
      }
      await apiClient.post(`/requests/${selected.app_id}/action`, {
        action,
        comments: resubmitInfo.trim(),
      });
      setActionMsg(`Application ${selected.app_id} updated (${action}).`);
      setResubmitInfo('');
      await loadRequests();
    } catch (err) {
      setError(getErrorMessage(err, `Failed to ${action.toLowerCase()} request.`));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-extrabold text-[#0F172A]">
            My Permission Requests & Passes
          </h1>
          <p className="text-sm text-slate-600">
            Track live review stages, respond to reviewer queries, and view rotating 6-digit passes.
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5 rounded-xl border border-sky-100 bg-white p-1">
          {[
            ['ALL', 'All'],
            ['APPROVED', 'Approved / Passes'],
            ['UNDER_REVIEW', 'Under Review'],
            ['INFO_REQUESTED', 'Info Needed'],
            ['DRAFT', 'Drafts'],
          ].map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setFilter(key)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                filter === key ? 'bg-sky-600 text-white' : 'text-slate-600 hover:bg-sky-50'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="glass-card p-10 text-center text-sm text-slate-500">Loading applications...</div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Request List */}
          <div className="lg:col-span-4 space-y-2.5">
            {filtered.length === 0 ? (
              <div className="glass-card p-6 text-center text-xs text-slate-500">
                No requests match this filter.
              </div>
            ) : (
              filtered.map((req) => (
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
                  <p className="mt-1.5 text-sm font-bold text-[#0F172A]">{req.short_reason}</p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {req.category} · {req.date}
                  </p>
                </button>
              ))
            )}
          </div>

          {/* Selected Request Detail */}
          <div className="lg:col-span-8 space-y-5">
            {selected ? (
              <>
                {APPROVED_STATUSES.includes(selected.status) && <TotpPassCard appId={selected.app_id} />}

                <div className="glass-card p-6 space-y-5">
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-sky-100 pb-4">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-sm font-bold text-sky-700">
                          {selected.app_id}
                        </span>
                        {selected.locked && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-semibold text-slate-700">
                            <Lock className="h-3 w-3" /> Locked
                          </span>
                        )}
                      </div>
                      <h2 className="mt-1 font-display text-xl font-bold text-[#0F172A]">
                        {selected.short_reason}
                      </h2>
                      <p className="text-xs text-slate-600 mt-1">
                        {selected.category} · {selected.venue} · {selected.date} ({selected.time_slot})
                      </p>
                    </div>
                    <span className="rounded-full border border-sky-200 bg-sky-50 px-3 py-1 text-xs font-bold text-sky-800">
                      {selected.status}
                    </span>
                  </div>

                  {error && (
                    <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs font-medium text-rose-800">
                      {error}
                    </div>
                  )}
                  {actionMsg && (
                    <div className="rounded-xl border border-teal-200 bg-teal-50 p-3 text-xs font-medium text-teal-900">
                      {actionMsg}
                    </div>
                  )}

                  <div className="rounded-xl bg-slate-50 p-4 text-sm text-slate-700 border border-slate-100">
                    <p className="text-xs font-bold uppercase text-slate-500 mb-1">Description</p>
                    <p>{selected.detailed_description}</p>
                    {selected.additional_info && (
                      <p className="mt-2 text-xs text-slate-600">
                        <strong>Additional Info:</strong> {selected.additional_info}
                      </p>
                    )}
                  </div>

                  {/* Documents */}
                  <div>
                    <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">
                      Supporting Documents
                    </h3>
                    {selected.documents?.length > 0 ? (
                      <div className="space-y-2">
                        {selected.documents.map((doc) => (
                          <div
                            key={doc.document_id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-sky-100 bg-white px-3.5 py-2.5 text-xs"
                          >
                            <div className="flex items-center gap-2">
                              <FileText className="h-4 w-4 text-sky-600" />
                              <span className="font-semibold text-[#0F172A]">{doc.filename}</span>
                            </div>
                            <div className="flex items-center gap-2">
                              {doc.duplicate_warning && (
                                <span className="inline-flex items-center gap-1 text-amber-700 font-semibold">
                                  <AlertTriangle className="h-3.5 w-3.5" /> Duplicate Hash Flag
                                </span>
                              )}
                              <span className="rounded-full bg-sky-50 px-2.5 py-0.5 font-semibold text-sky-800 border border-sky-100">
                                {doc.verification_status}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="text-xs text-slate-500">No documents uploaded.</p>
                    )}
                  </div>

                  {/* Draft / Info Requested Student Actions */}
                  {!selected.locked && (selected.status === 'DRAFT' || selected.status === 'INFO_REQUESTED') && (
                    <div className="rounded-2xl border border-sky-200 bg-sky-50/70 p-4 space-y-3">
                      <p className="text-xs font-bold text-[#0F172A]">
                        {selected.status === 'INFO_REQUESTED'
                          ? 'Reviewer Requested Additional Information'
                          : 'Draft Application Actions'}
                      </p>

                      <DocumentUpload
                        appId={selected.app_id}
                        uploadedDocs={[]}
                        onUploaded={() => loadRequests()}
                      />

                      {selected.status === 'INFO_REQUESTED' && (
                        <textarea
                          rows={2}
                          value={resubmitInfo}
                          onChange={(e) => setResubmitInfo(e.target.value)}
                          placeholder="Provide requested details or clarification..."
                          className="input-light"
                        />
                      )}

                      <div className="flex flex-wrap gap-2">
                        {selected.status === 'DRAFT' && (
                          <button
                            type="button"
                            onClick={() => handleAction('SUBMIT')}
                            className="btn-primary text-xs"
                          >
                            <Send className="h-3.5 w-3.5" /> Submit Now
                          </button>
                        )}
                        {selected.status === 'INFO_REQUESTED' && (
                          <button
                            type="button"
                            onClick={() => handleAction('RESUBMIT')}
                            className="btn-primary text-xs"
                          >
                            <RefreshCw className="h-3.5 w-3.5" /> Resubmit to Reviewer
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handleAction('CANCEL')}
                          className="btn-secondary text-xs text-rose-700 border-rose-200 bg-rose-50 hover:bg-rose-100"
                        >
                          Cancel Request
                        </button>
                      </div>
                    </div>
                  )}

                  {/* Visual Request Progress Tracker */}
                  <div>
                    <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-3">
                      Live Application Progress Tracker
                    </h3>
                    <StatusStepper
                      status={selected.status}
                      stages={selected.workflow_stages || []}
                      currentStageIndex={selected.current_stage_index || 0}
                      passGenerated={Boolean(selected.digital_pass)}
                    />
                  </div>
                </div>
              </>
            ) : (
              <div className="glass-card p-10 text-center text-sm text-slate-500">
                Select an application from the left to view tracking details and digital passes.
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};

export default StudentRequests;
