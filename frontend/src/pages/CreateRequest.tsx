import React, { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { AlertCircle, Bot, CheckCircle2, FileCheck2, Send, Sparkles } from 'lucide-react';
import apiClient, { getErrorMessage, isAiNotConfiguredError } from '../api/client';
import DocumentUpload, { UploadedDoc } from '../components/DocumentUpload';
import EligibilityBadge from '../components/EligibilityBadge';
import { EligibilityInfo } from '../context/AuthContext';

interface CategoryWorkflow {
  workflow_id: string;
  category: string;
  stages: string[];
  assigned_roles: string[];
  requires_document: boolean;
}

const requestFormSchema = z.object({
  category: z.string().min(2, 'Select a permission category.'),
  venue: z.string().min(2, 'Venue is required.'),
  date: z.string().min(8, 'Valid date is required.'),
  startTime: z.string().min(3, 'Start time is required.'),
  endTime: z.string().min(3, 'End time is required.'),
  shortReason: z.string().min(3, 'Short reason is required (at least 3 characters).'),
  detailedDescription: z.string().min(5, 'Detailed description is required (at least 5 characters).'),
  additionalInfo: z.string().optional(),
});

type RequestFormValues = z.infer<typeof requestFormSchema>;

const CreateRequest: React.FC = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const prefill = (location.state as Record<string, any> | null) || null;

  const [eligibility, setEligibility] = useState<EligibilityInfo | null>(null);
  const [categories, setCategories] = useState<CategoryWorkflow[]>([]);

  const [aiPrompt, setAiPrompt] = useState('');
  const [aiLoading, setAiLoading] = useState(false);
  const [aiChecklist, setAiChecklist] = useState<string[]>(prefill?.required_documents || []);
  const [aiNotice, setAiNotice] = useState<string | null>(
    prefill ? `${prefill.provider}: ${prefill.disclaimer}` : null
  );
  const [aiConfigWarning, setAiConfigWarning] = useState<string | null>(null);

  const [draftAppId, setDraftAppId] = useState<string | null>(null);
  const [uploadedDocs, setUploadedDocs] = useState<UploadedDoc[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const {
    register,
    watch,
    setValue,
    getValues,
    handleSubmit,
    formState: { errors },
  } = useForm<RequestFormValues>({
    resolver: zodResolver(requestFormSchema),
    defaultValues: {
      category: prefill?.category || 'Events and Hackathons',
      venue: prefill?.venue || '',
      date: prefill?.date || new Date().toISOString().slice(0, 10),
      startTime: prefill?.start_time || '14:00',
      endTime: prefill?.end_time || '17:00',
      shortReason: prefill?.short_reason || '',
      detailedDescription: prefill?.detailed_description || '',
      additionalInfo: '',
    },
  });

  const watchedCategory = watch('category');

  useEffect(() => {
    const loadInit = async () => {
      try {
        const [attRes, catRes] = await Promise.all([
          apiClient.get<EligibilityInfo>('/attendance/me'),
          apiClient.get<{ categories: CategoryWorkflow[] }>('/requests/categories/list'),
        ]);
        setEligibility(attRes.data);
        setCategories(catRes.data.categories || []);
      } catch {
        // handled by UI
      }
    };
    loadInit();
  }, []);

  const selectedWorkflow = categories.find((c) => c.category === watchedCategory);
  const docRequired = selectedWorkflow?.requires_document ?? true;
  const eligible = eligibility ? eligibility.eligible : true;

  const handleSmartFill = async () => {
    if (!aiPrompt.trim()) return;
    setAiLoading(true);
    setError(null);
    setAiConfigWarning(null);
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
      setAiNotice(`${data.provider} (${data.mode}) — ${data.disclaimer}`);
    } catch (err) {
      if (isAiNotConfiguredError(err)) {
        setAiConfigWarning(
          'AGENTIX AI is not configured yet. Add GEMINI_API_KEY or GROQ_API_KEY to backend/.env to enable live LLM extraction. You can complete the form manually below.'
        );
      } else {
        setError(getErrorMessage(err, 'Smart-Fill could not parse prompt.'));
      }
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
      detailed_description: vals.detailedDescription || 'Draft created for supporting document attachment.',
      additional_info: vals.additionalInfo || '',
      document_ids: [],
      submit: false,
    });
    setDraftAppId(res.data.app_id);
    return res.data.app_id;
  };

  const submitForm = async (vals: RequestFormValues, submitNow: boolean) => {
    setError(null);
    if (submitNow && !eligible) {
      setError(eligibility?.warning || 'Routine permissions are blocked below 75% attendance.');
      return;
    }
    if (submitNow && docRequired && uploadedDocs.length === 0) {
      setError(`Supporting document upload is mandatory for '${vals.category}'.`);
      return;
    }

    setSubmitting(true);
    try {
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
        navigate(`/requests?app=${draftAppId}`);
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
        navigate(`/requests?app=${res.data.app_id}`);
      }
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to save permission request.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="font-display text-2xl font-extrabold text-[#0F172A]">
          Apply for Digital Campus Permission
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Use AGENTIX Smart-Fill (when configured) or enter details directly. Supporting proof undergoes SHA-256 verification.
        </p>
      </div>

      {eligibility && (
        <EligibilityBadge
          percentage={eligibility.attendance_pct}
          eligible={eligibility.eligible}
          warning={eligibility.warning}
          showBanner
        />
      )}

      {/* AGENTIX AI Smart-Fill Box */}
      <div className="rounded-3xl border border-sky-200 bg-gradient-to-r from-sky-50 via-blue-50/70 to-white p-6 shadow-soft">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-sky-600 text-white">
            <Bot className="h-5 w-5" />
          </div>
          <div>
            <h2 className="font-display text-base font-bold text-[#0F172A]">
              AGENTIX AI Smart-Fill
            </h2>
            <p className="text-xs text-slate-600">
              Describe your permission request in plain English and review the auto-populated form.
            </p>
          </div>
        </div>

        <div className="mt-4 flex flex-col sm:flex-row gap-2.5">
          <input
            type="text"
            value={aiPrompt}
            onChange={(e) => setAiPrompt(e.target.value)}
            placeholder="e.g. I need access to the AI laboratory tomorrow from 2 PM to 5 PM for a college hackathon project."
            className="input-light flex-1"
          />
          <button
            type="button"
            onClick={handleSmartFill}
            disabled={aiLoading}
            className="btn-primary shrink-0"
          >
            <Sparkles className="h-4 w-4" />
            {aiLoading ? 'Calling AI...' : 'Smart-Fill Form'}
          </button>
        </div>

        {aiConfigWarning && (
          <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs font-medium text-amber-900">
            <strong>AI Configuration Required:</strong> {aiConfigWarning}
          </div>
        )}

        {aiNotice && (
          <p className="mt-3 rounded-xl border border-sky-200 bg-white px-3.5 py-2 text-xs text-sky-900">
            {aiNotice}
          </p>
        )}

        {aiChecklist.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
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
      </div>

      {/* Structured Form (react-hook-form + zod) */}
      <form className="glass-card p-6 space-y-5">
        {error && (
          <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs font-medium text-rose-800">
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-600 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">
              Permission Category
            </label>
            <select className="input-light" {...register('category')}>
              {(categories.length > 0
                ? categories.map((c) => c.category)
                : [
                    'Events and Hackathons',
                    'Lab Access',
                    'Equipment Requests',
                    'Sports Activities',
                    'NSS / Student Activities',
                    'Medical Reasons',
                    'Academic Activities',
                    'Personal Reasons',
                    'Other',
                  ]
              ).map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">Venue</label>
            <input
              type="text"
              placeholder="e.g., Sagara AI Lab / Main Auditorium"
              className="input-light"
              {...register('venue')}
            />
            {errors.venue && <p className="mt-1 text-xs text-rose-600">{errors.venue.message}</p>}
          </div>
        </div>

        {selectedWorkflow && (
          <div className="rounded-xl border border-sky-100 bg-sky-50/60 px-4 py-2.5 text-xs text-sky-900 flex flex-wrap items-center justify-between gap-2">
            <span>
              <strong>Approval Pipeline:</strong> {selectedWorkflow.stages.join(' → ')}
            </span>
            <span className="font-semibold">
              {selectedWorkflow.requires_document ? 'Supporting Document Mandatory' : 'Document Optional'}
            </span>
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">Date</label>
            <input type="date" className="input-light" {...register('date')} />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">Start Time</label>
            <input type="time" className="input-light" {...register('startTime')} />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">End Time</label>
            <input type="time" className="input-light" {...register('endTime')} />
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1.5">Short Reason</label>
          <input
            type="text"
            placeholder="Concise purpose of permission"
            className="input-light"
            {...register('shortReason')}
          />
          {errors.shortReason && <p className="mt-1 text-xs text-rose-600">{errors.shortReason.message}</p>}
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1.5">
            Detailed Description
          </label>
          <textarea
            rows={3}
            placeholder="Provide activity schedule, faculty supervisor, or justification..."
            className="input-light"
            {...register('detailedDescription')}
          />
          {errors.detailedDescription && (
            <p className="mt-1 text-xs text-rose-600">{errors.detailedDescription.message}</p>
          )}
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1.5">
            Additional Information (Optional)
          </label>
          <input
            type="text"
            placeholder="Team ID, faculty contact, or equipment list"
            className="input-light"
            {...register('additionalInfo')}
          />
        </div>

        <div className="pt-2 border-t border-sky-100">
          <div className="flex items-center justify-between mb-2">
            <label className="text-xs font-semibold text-slate-700 flex items-center gap-1.5">
              <FileCheck2 className="h-4 w-4 text-sky-600" />
              Supporting Document {docRequired ? '(Mandatory)' : '(Optional)'}
            </label>
            {draftAppId && (
              <span className="font-mono text-xs font-semibold text-sky-700">
                Draft ID: {draftAppId}
              </span>
            )}
          </div>
          <DocumentUpload
            appId={draftAppId}
            onEnsureDraft={ensureDraftCreated}
            uploadedDocs={uploadedDocs}
            onUploaded={(doc) => setUploadedDocs((prev) => [...prev, doc])}
          />
        </div>

        <div className="flex flex-wrap items-center justify-end gap-3 pt-3 border-t border-sky-100">
          <button
            type="button"
            onClick={handleSubmit((vals) => submitForm(vals, false))}
            disabled={submitting}
            className="btn-secondary"
          >
            Save as Draft
          </button>
          <button
            type="button"
            onClick={handleSubmit((vals) => submitForm(vals, true))}
            disabled={submitting || !eligible}
            className="btn-primary"
          >
            <Send className="h-4 w-4" />
            {submitting ? 'Submitting...' : 'Submit Permission Request'}
          </button>
        </div>
      </form>
    </div>
  );
};

export default CreateRequest;
