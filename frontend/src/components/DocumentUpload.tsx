import React, { useState } from 'react';
import { AlertTriangle, CheckCircle2, FileText, UploadCloud } from 'lucide-react';
import apiClient, { getErrorMessage } from '../api/client';

export interface UploadedDoc {
  document_id: string;
  filename: string;
  file_hash: string;
  file_size: number;
  ocr_note?: string;
  duplicate_of?: string | null;
  duplicate_warning?: string | null;
  verification_status: string;
}

interface DocumentUploadProps {
  appId: string | null;
  onEnsureDraft?: () => Promise<string>;
  uploadedDocs: UploadedDoc[];
  onUploaded: (doc: UploadedDoc) => void;
  disabled?: boolean;
}

const DocumentUpload: React.FC<DocumentUploadProps> = ({
  appId,
  onEnsureDraft,
  uploadedDocs,
  onUploaded,
  disabled = false,
}) => {
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [duplicateAlert, setDuplicateAlert] = useState<string | null>(null);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const ext = file.name.split('.').pop()?.toLowerCase() || '';
    if (!['pdf', 'png', 'jpg', 'jpeg'].includes(ext)) {
      setError('Unsupported file format. Please upload PDF, PNG, JPG, or JPEG.');
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setError('File size must be under 5 MB.');
      return;
    }

    try {
      setError(null);
      setDuplicateAlert(null);
      setUploading(true);

      let targetAppId = appId;
      if (!targetAppId && onEnsureDraft) {
        targetAppId = await onEnsureDraft();
      }
      if (!targetAppId) {
        setError('Unable to initialize application draft for upload.');
        return;
      }

      const formData = new FormData();
      formData.append('file', file);
      const res = await apiClient.post(`/requests/${targetAppId}/upload`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });

      const doc = res.data.document as UploadedDoc;
      if (res.data.duplicate_detected && res.data.warning) {
        setDuplicateAlert(res.data.warning);
      }
      onUploaded(doc);
    } catch (err) {
      setError(getErrorMessage(err, 'Document upload failed.'));
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  return (
    <div className="space-y-3">
      <label
        className={`flex flex-col items-center justify-center rounded-2xl border-2 border-dashed px-4 py-6 text-center transition ${
          disabled
            ? 'cursor-not-allowed border-slate-200 bg-slate-50 text-slate-400'
            : 'cursor-pointer border-sky-200 bg-sky-50/50 hover:border-sky-400 hover:bg-sky-50'
        }`}
      >
        <UploadCloud className="h-8 w-8 text-sky-600" />
        <p className="mt-2 text-sm font-semibold text-[#0F172A]">
          {uploading ? 'Uploading & calculating SHA-256 hash...' : 'Upload Supporting Document'}
        </p>
        <p className="mt-1 text-xs text-slate-500">
          Accepted formats: PDF, PNG, JPG, JPEG (Max 5 MB) · SHA-256 duplicate protection enabled
        </p>
        <input
          type="file"
          accept=".pdf,.png,.jpg,.jpeg"
          onChange={handleFileChange}
          disabled={disabled || uploading}
          className="hidden"
        />
      </label>

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs font-medium text-rose-800">
          <AlertTriangle className="h-4 w-4 shrink-0 text-rose-600" />
          <span>{error}</span>
        </div>
      )}

      {duplicateAlert && (
        <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs font-medium text-amber-900">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
          <div>
            <p className="font-semibold">Human Review Flagged</p>
            <p>{duplicateAlert}</p>
          </div>
        </div>
      )}

      {uploadedDocs.length > 0 && (
        <div className="space-y-2">
          {uploadedDocs.map((doc) => (
            <div
              key={doc.document_id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-sky-100 bg-white px-3.5 py-2.5 text-xs shadow-xs"
            >
              <div className="flex items-center gap-2.5">
                <FileText className="h-4 w-4 text-sky-600" />
                <div>
                  <p className="font-semibold text-[#0F172A]">{doc.filename}</p>
                  <p className="font-mono text-[11px] text-slate-500">
                    SHA-256: {doc.file_hash.slice(0, 18)}...
                  </p>
                </div>
              </div>
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-semibold ${
                  doc.duplicate_warning
                    ? 'bg-amber-50 text-amber-800 border border-amber-200'
                    : 'bg-teal-50 text-[#0D9488] border border-teal-200'
                }`}
              >
                <CheckCircle2 className="h-3 w-3" />
                {doc.verification_status}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default DocumentUpload;
