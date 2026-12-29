import React, { useCallback, useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import {
  AlertCircle,
  AlertTriangle,
  Bot,
  CalendarCheck,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  FileCheck2,
  FileText,
  KeyRound,
  RefreshCw,
  Send,
  Sparkles,
  XCircle,
} from 'lucide-react';
import apiClient, { getErrorMessage, isAiNotConfiguredError } from '../api/client';
import DashboardCard from '../components/DashboardCard';
import DocumentUpload, { UploadedDoc } from '../components/DocumentUpload';
import EligibilityBadge from '../components/EligibilityBadge';
import StatusStepper, { StageStep } from '../components/StatusStepper';
import TotpPassCard from '../components/TotpPassCard';
import { EligibilityInfo, useAuth } from '../context/AuthContext';

interface CategoryWorkflow {
  workflow_id: string;
  category: string;
  stages: string[];
  assigned_roles: string[];
  requires_document: boolean;
}

interface StudentRequestItem {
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

const STATUS_STYLE: Record<string, string> = {
  APPROVED: 'bg-teal-50 text-[#0D9488] border-teal-200',
  APPROVED_LOCKED: 'bg-teal-50 text-[#0D9488] border-teal-200',
  CHECKED_IN: 'bg-teal-50 text-[#0D9488] border-teal-200',
  CHECKED_OUT: 'bg-sky-50 text-sky-800 border-sky-200',
  CLOSED: 'bg-slate-100 text-slate-700 border-slate-200',
  REJECTED: 'bg-rose-50 text-rose-700 border-rose-200',
  INFO_REQUESTED: 'bg-amber-50 text-amber-800 border-amber-200',
  UNDER_REVIEW: 'bg-sky-50 text-sky-800 border-sky-200',
  SUBMITTED: 'bg-sky-50 text-sky-700 border-sky-200',
  RESUBMITTED: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  DRAFT: 'bg-slate-100 text-slate-600 border-slate-200',
  CANCELLED: 'bg-slate-100 text-slate-500 border-slate-200',
};

const quickApplySchema = z.object({
  category: z.string().min(2),
  venue: z.string().min(2, 'Venue is required.'),
  date: z.string().min(8, 'Valid date is required.'),
  startTime: z.string().min(3, 'Start time is required.'),
  endTime: z.string().min(3, 'End time is required.'),
  shortReason: z.string().min(3, 'Short reason is required.'),
  detailedDescription: z.string().min(5, 'Detailed description is required.'),
  additionalInfo: z.string().optional(),
});

type QuickApplyValues = z.infer<typeof quickApplySchema>;

const StudentDashboard: React.FC = () => {
  const { user } = useAuth();
  const draftStorageKey = user ? `pt_student_draft_${user.user_id}` : 'pt_student_draft';

  const [eligibility, setEligibility] = useState<EligibilityInfo | null>(user?.eligibility || null);
  const [requests, setRequests] = useState<StudentRequestItem[]>([]);
  const [categories, setCategories] = useState<CategoryWorkflow[]>([]);
  const [aiStatus, setAiStatus] = useState<{ configured: boolean; verified: boolean; provider?: string; message?: string } | null>(null);
  const [loading, setLoading] = useState(true);

  // Unified One-Screen Smart-Fill + Review-and-Submit state
  const [aiPrompt, setAiPrompt] = useState(() => {
    try {
      const saved = sessionStorage.getItem(draftStorageKey);
      return saved ? JSON.parse(saved).aiPrompt || '' : '';
    } catch {
      return '';
    }
  });
  const [showReviewForm, setShowReviewForm] = useState(() => {
    try {
      const saved = sessionStorage.getItem(draftStorageKey);
      return saved ? Boolean(JSON.parse(saved).venue || JSON.parse(saved).shortReason) : false;
    } catch {
      return false;
    }
  });
  const [aiLoading, setAiLoading] = useState(false);
  const [aiChecklist, setAiChecklist] = useState<string[]>([]);
  const [aiBadgeMsg, setAiBadgeMsg] = useState<string | null>(null);
  const [draftAppId, setDraftAppId] = useState<string | null>(null);
  const [uploadedDocs, setUploadedDocs] = useState<UploadedDoc[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [formSuccess, setFormSuccess] = useState<string | null>(null);

  // Inline selected request tracker & subject attendance toggle
  const [selectedAppId, setSelectedAppId] = useState<string | null>(null);
  const [showSubjects, setShowSubjects] = useState(false);
  const [resubmitComment, setResubmitComment] = useState('');

  const savedDraft = (() => {
    try {
      const raw = sessionStorage.getItem(draftStorageKey);
      return raw ? JSON.parse(raw) : {};
    } catch {
      return {};
    }
  })();

  const {
    register,
    watch,
    setValue,
    getValues,
    reset,
    handleSubmit,
    formState: { errors },
  } = useForm<QuickApplyValues>({
    resolver: zodResolver(quickApplySchema),
    defaultValues: {
      category: savedDraft.category || 'Events and Hackathons',
      venue: savedDraft.venue || '',
      date: savedDraft.date || new Date(Date.now() + 86400000).toISOString().slice(0, 10),
      startTime: savedDraft.startTime || '14:00',
      endTime: savedDraft.endTime || '17:00',
      shortReason: savedDraft.shortReason || '',
      detailedDescription: savedDraft.detailedDescription || '',
      additionalInfo: savedDraft.additionalInfo || '',
    },
  });

  const watchedAll = watch();

  // Persist form inputs safely in sessionStorage so accidental navigation doesn't wipe entries
  useEffect(() => {
    try {
      sessionStorage.setItem(
        draftStorageKey,
        JSON.stringify({ aiPrompt, ...watchedAll })
      );
    } catch {
      // ignore storage quota errors
    }
  }, [aiPrompt, watchedAll, draftStorageKey]);

  const loadDashboardData = useCallback(async () => {
    try {
      const [attRes, reqRes, catRes, aiRes] = await Promise.all([
        apiClient.get<EligibilityInfo>('/attendance/me'),
        apiClient.get<{ requests: StudentRequestItem[] }>('/requests/me'),
        apiClient.get<{ categories: CategoryWorkflow[] }>('/requests/categories/list'),
        apiClient.get('/ai/status'),
      ]);
      setEligibility(attRes.data);
      const reqList = reqRes.data.requests || [];
      setRequests(reqList);
      setCategories(catRes.data.categories || []);
      setAiStatus(aiRes.data);
      setSelectedAppId((prev) => prev || (reqList[0]?.app_id ?? null));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboardData();
    // Real-time background status refresh (15s) so newly approved QR passes appear automatically
    const interval = window.setInterval(loadDashboardData, 15000);
    return () => window.clearInterval(interval);
  }, [loadDashboardData]);

  if (!user) return null;

  const pct = eligibility?.attendance_pct ?? 0;
  const isEligible = eligibility?.eligible ?? false;
  const approvedPasses = requests.filter((r) => APPROVED_STATUSES.includes(r.status) && r.digital_pass);
  const activePassAppId = approvedPasses[0]?.app_id || null;
  const selectedRequest = requests.find((r) => r.app_id === selectedAppId) || requests[0] || null;
  const selectedWorkflow = categories.find((c) => c.category === watchedAll.category);
  const docRequired = selectedWorkflow?.requires_document ?? true;

  const handleSmartFill = async () => {
    if (!aiPrompt.trim()) {
      setFormError('Describe your permission requirement first.');
      return;
    }
    setAiLoading(true);
    setFormError(null);
    setFormSuccess(null);
    try {
      const res = await apiClient.post('/ai/smart-fill', { prompt: aiPrompt });
      const data = res.data;
      setValue('category', data.category);
      setValue('venue', data.venue);
      setValue('date', data.date);
      setValue('startTime', data.start_time);
      setValue('endTime', data.end_time);
      setValue('shortReason', data.short_reason);
      setValue('detailedDescription', data.detailed_description);
      setAiChecklist(data.required_documents || []);
      setAiBadgeMsg(`${data.provider} (${data.mode}) — Review & attach proof below to submit.`);
      setShowReviewForm(true);
    } catch (err) {
      if (isAiNotConfiguredError(err)) {
        setFormError('AGENTIX AI is not configured on backend. Configure GEMINI_API_KEY in backend/.env or fill manually.');
      } else {
        setFormError(getErrorMessage(err, 'Smart-Fill failed. You can expand the form manually below.'));
      }
      setShowReviewForm(true);
    } finally {
      setAiLoading(false);
    }
  };

  const ensureDraftCreated = async (): Promise<string> => {
    if (draftAppId) return draftAppId;
    const vals = getValues();
    const res = await apiClient.post('/requests', {
      category: vals.category,
      venue: vals.venue || 'Campus Venue',
      date: vals.date,
      start_time: vals.startTime,
      end_time: vals.endTime,
      short_reason: vals.shortReason || 'Supporting proof attached',
      detailed_description: vals.detailedDescription || 'Draft created for document attachment.',
      additional_info: vals.additionalInfo || '',
      document_ids: [],
      submit: false,
    });
    setDraftAppId(res.data.app_id);
    return res.data.app_id;
  };

  const onSubmitPermission = async (vals: QuickApplyValues, submitNow: boolean) => {
    setFormError(null);
    setFormSuccess(null);

    if (submitNow && !isEligible) {
      setFormError(eligibility?.warning || 'Routine permissions are blocked below 75% attendance.');
      return;
    }
    if (submitNow && docRequired && uploadedDocs.length === 0) {
      setFormError(`Supporting document upload is mandatory for '${vals.category}'.`);
      return;
    }

    setSubmitting(true);
    try {
      let resultAppId = draftAppId;
      if (draftAppId) {
        await apiClient.put(`/requests/${draftAppId}`, {
          category: vals.category,
          venue: vals.venue,
          date: vals.date,
          start_time: vals.startTime,
          end_time: vals.endTime,
          short_reason: vals.shortReason,
          detailed_description: vals.detailedDescription,
          additional_info: vals.additionalInfo || '',
        });
        if (submitNow) {
          await apiClient.post(`/requests/${draftAppId}/action`, { action: 'SUBMIT' });
        }
      } else {
        const res = await apiClient.post('/requests', {
          category: vals.category,
          venue: vals.venue,
          date: vals.date,
          start_time: vals.startTime,
          end_time: vals.endTime,
          short_reason: vals.shortReason,
          detailed_description: vals.detailedDescription,
          additional_info: vals.additionalInfo || '',
          document_ids: uploadedDocs.map((d) => d.document_id),
          submit: submitNow,
        });
        resultAppId = res.data.app_id;
      }

      sessionStorage.removeItem(draftStorageKey);
      setAiPrompt('');
      setDraftAppId(null);
      setUploadedDocs([]);
      setAiChecklist([]);
      setAiBadgeMsg(null);
      setShowReviewForm(false);
      reset();
      await loadDashboardData();
      if (resultAppId) setSelectedAppId(resultAppId);
      setFormSuccess(
        submitNow
          ? `Application ${resultAppId} submitted into the approval workflow!`
          : `Draft ${resultAppId} saved.`
      );
    } catch (err) {
      setFormError(getErrorMessage(err, 'Failed to submit permission request.'));
    } finally {
      setSubmitting(false);
    }
  };

  const handleExistingAction = async (appId: string, action: 'SUBMIT' | 'RESUBMIT' | 'CANCEL') => {
    setFormError(null);
    setFormSuccess(null);
    try {
      if (action === 'RESUBMIT' && resubmitComment.trim()) {
        await apiClient.put(`/requests/${appId}`, { additional_info: resubmitComment.trim() });
      }
      await apiClient.post(`/requests/${appId}/action`, {
        action,
        comments: resubmitComment.trim(),
      });
      setResubmitComment('');
      setFormSuccess(`Application ${appId} updated (${action}).`);
      await loadDashboardData();
    } catch (err) {
      setFormError(getErrorMessage(err, `Failed to ${action.toLowerCase()} request.`));
    }
  };

  const pendingReqs = requests.filter((r) =>
    ['SUBMITTED', 'UNDER_REVIEW', 'INFO_REQUESTED', 'RESUBMITTED'].includes(r.status)
  ).length;
  const rejectedReqs = requests.filter((r) => r.status === 'REJECTED').length;

  return (
    <div className="space-y-6">
      {/* 1. Unified Student Header + Attendance Gatekeeper */}
      <div className="rounded-3xl border border-sky-200 bg-gradient-to-r from-white via-sky-50/80 to-blue-50 p-6 shadow-soft">
        <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-sky-700">
                Unified Student Workspace
              </span>
              {aiStatus && (
                <span
                  className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
                    aiStatus.configured && aiStatus.verified
                      ? 'border-teal-200 bg-teal-50 text-[#0D9488]'
                      : 'border-amber-200 bg-amber-50 text-amber-800'
                  }`}
                >
                  <Sparkles className="h-3 w-3" />
                  {aiStatus.configured && aiStatus.verified
                    ? `AI Ready: ${aiStatus.provider}`
                    : 'AI Key Required'}
                </span>
              )}
            </div>
            <h1 className="mt-1 font-display text-2xl font-extrabold text-[#0F172A]">
              Welcome back, {user.full_name || user.name}
            </h1>
            <div className="mt-2 flex flex-wrap items-center gap-2.5 text-xs font-medium text-slate-600">
              <span className="rounded-lg bg-white px-2.5 py-1 border border-sky-100">
                Reg No: <strong className="text-[#0F172A]">{user.registration_number || user.roll_number}</strong>
              </span>
              <span className="rounded-lg bg-white px-2.5 py-1 border border-sky-100">
                {user.department}
              </span>
              <span className="rounded-lg bg-white px-2.5 py-1 border border-sky-100">
                {user.year || '3rd Year'} · {user.semester || '6th Sem'}
              </span>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setShowSubjects((s) => !s)}
            className="btn-secondary bg-white text-xs self-start md:self-center"
          >
            <CalendarCheck className="h-4 w-4 text-sky-600" />
            {showSubjects ? 'Hide Subject Breakdown' : 'Subject Attendance'}
            {showSubjects ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          </button>
        </div>

        <div className="mt-4">
          <EligibilityBadge
            percentage={pct}
            eligible={isEligible}
            warning={eligibility?.warning}
            showBanner={!loading}
          />
        </div>

        {showSubjects && eligibility?.subjects && (
          <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3 border-t border-sky-100 pt-4">
            {eligibility.subjects.map((sub) => (
              <div key={sub.subject_code} className="rounded-xl bg-white p-3 border border-sky-100 text-xs flex justify-between items-center">
                <div>
                  <p className="font-bold text-[#0F172A]">{sub.subject_code}</p>
                  <p className="text-slate-500">{sub.subject_name}</p>
                </div>
                <span className={`font-bold ${sub.percentage >= 75 ? 'text-[#0D9488]' : 'text-rose-600'}`}>
                  {sub.percentage.toFixed(1)}%
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* KPI Summary Strip */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <DashboardCard
          title="Attendance"
          value={`${pct.toFixed(1)}%`}
          subtitle={eligibility ? `${eligibility.present_days}/${eligibility.total_days} classes` : 'Loading...'}
          icon={<CalendarCheck className="h-5 w-5" />}
          accent={isEligible ? 'teal' : 'rose'}
        />
        <DashboardCard title="Total Requests" value={requests.length} subtitle="All applications" icon={<FileText className="h-5 w-5" />} accent="sky" />
        <DashboardCard title="In Progress" value={pendingReqs} subtitle="Awaiting review" icon={<Clock className="h-5 w-5" />} accent="amber" />
        <DashboardCard title="Active Passes" value={approvedPasses.length} subtitle="QR + TOTP ready" icon={<KeyRound className="h-5 w-5" />} accent="teal" />
        <DashboardCard title="Rejected" value={rejectedReqs} subtitle="Closed requests" icon={<XCircle className="h-5 w-5" />} accent="rose" />
      </div>

      {/* 2. Automatic Active QR + TOTP Pass Display (Zero Extra Navigation!) */}
      {activePassAppId && (
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-lg font-bold text-[#0F172A] flex items-center gap-2">
              <KeyRound className="h-5 w-5 text-[#0D9488]" />
              Active Digital Permission Pass
            </h2>
            {approvedPasses.length > 1 && (
              <span className="text-xs text-slate-500">
                +{approvedPasses.length - 1} more approved pass(es) in your list below
              </span>
            )}
          </div>
          <TotpPassCard appId={activePassAppId} />
        </div>
      )}

      {/* 3. Inline Describe → Smart-Fill → Review & Submit Card (One-Screen Student Flow!) */}
      <div className="rounded-3xl border border-sky-200 bg-white p-6 shadow-soft space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-sky-600 text-white">
              <Bot className="h-5 w-5" />
            </div>
            <div>
              <h2 className="font-display text-lg font-bold text-[#0F172A]">
                Quick Permission Application (AGENTIX Smart-Fill)
              </h2>
              <p className="text-xs text-slate-600">
                Describe what you need in 1 sentence — AI populates the form so you only review, attach proof, and submit.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setShowReviewForm((s) => !s)}
            className="btn-secondary text-xs"
          >
            {showReviewForm ? 'Collapse Form' : 'Open Manual Form'}
          </button>
        </div>

        {/* One-Click AI Prompt Input */}
        <div className="flex flex-col sm:flex-row gap-2.5">
          <input
            type="text"
            value={aiPrompt}
            onChange={(e) => setAiPrompt(e.target.value)}
            placeholder="e.g. I need Sagara AI Lab tomorrow from 2 PM to 5 PM for a hackathon team project."
            className="input-light flex-1"
          />
          <button
            type="button"
            onClick={handleSmartFill}
            disabled={aiLoading}
            className="btn-primary shrink-0"
          >
            <Sparkles className="h-4 w-4" />
            {aiLoading ? 'Smart-Filling...' : 'Smart-Fill & Review'}
          </button>
        </div>

        {formError && (
          <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs font-medium text-rose-800">
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-600 mt-0.5" />
            <span>{formError}</span>
          </div>
        )}

        {formSuccess && (
          <div className="flex items-start gap-2 rounded-xl border border-teal-200 bg-teal-50 p-3.5 text-xs font-semibold text-teal-900">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#0D9488] mt-0.5" />
            <span>{formSuccess}</span>
          </div>
        )}

        {aiBadgeMsg && (
          <div className="rounded-xl border border-sky-200 bg-sky-50 px-3.5 py-2.5 text-xs font-medium text-sky-900">
            {aiBadgeMsg}
          </div>
        )}

        {showReviewForm && (
          <form className="space-y-4 border-t border-sky-100 pt-5">
            {aiChecklist.length > 0 && (
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="font-semibold text-slate-700">Suggested Proof:</span>
                {aiChecklist.map((item) => (
                  <span
                    key={item}
                    className="inline-flex items-center gap-1 rounded-full border border-teal-200 bg-teal-50 px-2.5 py-0.5 font-medium text-[#0D9488]"
                  >
                    <CheckCircle2 className="h-3 w-3" />
                    {item}
                  </span>
                ))}
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
              <div className="lg:col-span-2">
                <label className="block text-xs font-semibold text-slate-700 mb-1">Category</label>
                <select className="input-light" {...register('category')}>
                  {(categories.length > 0
                    ? categories.map((c) => c.category)
                    : ['Events and Hackathons', 'Lab Access', 'Equipment Requests', 'Sports Activities', 'Medical Reasons', 'Academic Activities', 'Personal Reasons', 'Other']
                  ).map((cat) => (
                    <option key={cat} value={cat}>{cat}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Venue</label>
                <input type="text" placeholder="Sagara AI Lab" className="input-light" {...register('venue')} />
                {errors.venue && <p className="mt-1 text-[11px] text-rose-600">{errors.venue.message}</p>}
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Date</label>
                <input type="date" className="input-light" {...register('date')} />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Start</label>
                  <input type="time" className="input-light px-2" {...register('startTime')} />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">End</label>
                  <input type="time" className="input-light px-2" {...register('endTime')} />
                </div>
              </div>
            </div>

            {selectedWorkflow && (
              <div className="rounded-xl bg-sky-50/70 px-3.5 py-2 text-xs text-sky-900 border border-sky-100 flex flex-wrap justify-between gap-2">
                <span><strong>Pipeline:</strong> {selectedWorkflow.stages.join(' → ')}</span>
                <span className="font-semibold">{docRequired ? 'Document Mandatory' : 'Document Optional'}</span>
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Short Reason</label>
                <input type="text" placeholder="Hackathon project" className="input-light" {...register('shortReason')} />
                {errors.shortReason && <p className="mt-1 text-[11px] text-rose-600">{errors.shortReason.message}</p>}
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Additional Info (Optional)</label>
                <input type="text" placeholder="Team ID or supervisor name" className="input-light" {...register('additionalInfo')} />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Detailed Description</label>
              <textarea rows={2} className="input-light" {...register('detailedDescription')} />
              {errors.detailedDescription && (
                <p className="mt-1 text-[11px] text-rose-600">{errors.detailedDescription.message}</p>
              )}
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="text-xs font-semibold text-slate-700 flex items-center gap-1.5">
                  <FileCheck2 className="h-4 w-4 text-sky-600" />
                  Supporting Document {docRequired ? '(Mandatory)' : '(Optional)'}
                </label>
                {draftAppId && <span className="font-mono text-xs text-sky-700">Draft: {draftAppId}</span>}
              </div>
              <DocumentUpload
                appId={draftAppId}
                onEnsureDraft={ensureDraftCreated}
                uploadedDocs={uploadedDocs}
                onUploaded={(doc) => setUploadedDocs((prev) => [...prev, doc])}
              />
            </div>

            <div className="flex flex-wrap justify-end gap-2.5 pt-2 border-t border-sky-100">
              <button
                type="button"
                onClick={handleSubmit((vals) => onSubmitPermission(vals, false))}
                disabled={submitting}
                className="btn-secondary text-xs"
              >
                Save Draft
              </button>
              <button
                type="button"
                onClick={handleSubmit((vals) => onSubmitPermission(vals, true))}
                disabled={submitting || !isEligible}
                className="btn-primary text-xs"
              >
                <Send className="h-4 w-4" />
                {submitting ? 'Submitting...' : 'Review & Submit Request'}
              </button>
            </div>
          </form>
        )}
      </div>

      {/* 4. Inline Applications & Live Approval Tracker (Split Pane on Dashboard) */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-5 glass-card p-5 space-y-3">
          <div className="flex items-center justify-between border-b border-sky-100 pb-3">
            <h2 className="font-display text-base font-bold text-[#0F172A]">My Applications</h2>
            <button
              type="button"
              onClick={loadDashboardData}
              className="text-xs font-semibold text-sky-700 hover:underline inline-flex items-center gap-1"
            >
              <RefreshCw className="h-3 w-3" /> Refresh
            </button>
          </div>

          {loading ? (
            <p className="text-xs text-slate-500 py-8 text-center">Loading applications...</p>
          ) : requests.length === 0 ? (
            <p className="text-xs text-slate-500 py-8 text-center">No requests submitted yet.</p>
          ) : (
            <div className="space-y-2.5 max-h-[460px] overflow-y-auto pr-1">
              {requests.map((req) => (
                <button
                  key={req.app_id}
                  type="button"
                  onClick={() => setSelectedAppId(req.app_id)}
                  className={`w-full text-left rounded-2xl border p-3.5 transition ${
                    selectedRequest?.app_id === req.app_id
                      ? 'border-sky-400 bg-sky-50/90 shadow-xs'
                      : 'border-sky-100 bg-white hover:border-sky-200'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-sky-700">{req.app_id}</span>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${
                        STATUS_STYLE[req.status] || 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {req.status}
                    </span>
                  </div>
                  <p className="mt-1 text-sm font-bold text-[#0F172A]">{req.short_reason}</p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {req.category} · {req.venue} · {req.date}
                  </p>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="lg:col-span-7 glass-card p-6 space-y-4">
          {selectedRequest ? (
            <>
              <div className="flex flex-wrap items-start justify-between gap-2 border-b border-sky-100 pb-3">
                <div>
                  <span className="font-mono text-xs font-bold text-sky-700">{selectedRequest.app_id}</span>
                  <h3 className="font-display text-lg font-bold text-[#0F172A]">{selectedRequest.short_reason}</h3>
                  <p className="text-xs text-slate-600">
                    {selectedRequest.category} · {selectedRequest.venue} · {selectedRequest.date} ({selectedRequest.time_slot})
                  </p>
                </div>
                <span className={`rounded-full border px-3 py-1 text-xs font-bold ${STATUS_STYLE[selectedRequest.status] || ''}`}>
                  {selectedRequest.status}
                </span>
              </div>

              {selectedRequest.documents?.some((d) => d.duplicate_warning) && (
                <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                  <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
                  <span>Duplicate attachment flagged for reviewer verification.</span>
                </div>
              )}

              {!selectedRequest.locked &&
                (selectedRequest.status === 'DRAFT' || selectedRequest.status === 'INFO_REQUESTED') && (
                  <div className="rounded-2xl border border-sky-200 bg-sky-50/70 p-4 space-y-3">
                    <p className="text-xs font-bold text-[#0F172A]">
                      {selectedRequest.status === 'INFO_REQUESTED'
                        ? 'Reviewer Requested Additional Information'
                        : 'Complete & Submit Draft'}
                    </p>
                    <DocumentUpload
                      appId={selectedRequest.app_id}
                      uploadedDocs={[]}
                      onUploaded={() => loadDashboardData()}
                    />
                    {selectedRequest.status === 'INFO_REQUESTED' && (
                      <textarea
                        rows={2}
                        value={resubmitComment}
                        onChange={(e) => setResubmitComment(e.target.value)}
                        placeholder="Provide requested clarification..."
                        className="input-light"
                      />
                    )}
                    <div className="flex gap-2">
                      {selectedRequest.status === 'DRAFT' && (
                        <button
                          type="button"
                          onClick={() => handleExistingAction(selectedRequest.app_id, 'SUBMIT')}
                          className="btn-primary text-xs"
                        >
                          Submit Now
                        </button>
                      )}
                      {selectedRequest.status === 'INFO_REQUESTED' && (
                        <button
                          type="button"
                          onClick={() => handleExistingAction(selectedRequest.app_id, 'RESUBMIT')}
                          className="btn-primary text-xs"
                        >
                          Resubmit Application
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => handleExistingAction(selectedRequest.app_id, 'CANCEL')}
                        className="btn-secondary text-xs text-rose-700 border-rose-200 bg-rose-50"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                )}

              <StatusStepper
                status={selectedRequest.status}
                stages={selectedRequest.workflow_stages || []}
                currentStageIndex={selectedRequest.current_stage_index || 0}
                passGenerated={Boolean(selectedRequest.digital_pass)}
              />

              {APPROVED_STATUSES.includes(selectedRequest.status) && selectedRequest.app_id !== activePassAppId && (
                <TotpPassCard appId={selectedRequest.app_id} />
              )}
            </>
          ) : (
            <p className="text-sm text-slate-500 py-10 text-center">
              Select an application or submit a new one above to see live progress tracking.
            </p>
          )}
        </div>
      </div>
    </div>
  );
};

export default StudentDashboard;
