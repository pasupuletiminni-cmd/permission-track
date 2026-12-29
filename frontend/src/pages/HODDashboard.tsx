import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CheckCircle2, Clock, FileCheck, ShieldCheck } from 'lucide-react';
import apiClient from '../api/client';
import DashboardCard from '../components/DashboardCard';

const HODDashboard: React.FC = () => {
  const [requests, setRequests] = useState<any[]>([]);
  const [dashboard, setDashboard] = useState<any>(null);
  const [auditCheck, setAuditCheck] = useState<any>(null);
  const [auditAppId, setAuditAppId] = useState('PT-2026-0001');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([apiClient.get('/requests'), apiClient.get('/admin/dashboard')])
      .then(([reqRes, dashRes]) => {
        setRequests(reqRes.data.requests || []);
        setDashboard(dashRes.data);
      })
      .finally(() => setLoading(false));
  }, []);

  const hodQueue = requests.filter(
    (r) => r.assigned_role === 'hod' && ['SUBMITTED', 'UNDER_REVIEW', 'RESUBMITTED'].includes(r.status)
  );

  const verifyChain = async () => {
    const res = await apiClient.get(`/audit/${auditAppId}/verify`);
    setAuditCheck(res.data);
  };

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-bold uppercase tracking-wider text-sky-700">
          Head of Department Portal
        </p>
        <h1 className="mt-1 font-display text-2xl font-extrabold text-[#0F172A]">
          Department Approvals & Audit Oversight
        </h1>
      </div>

      {dashboard && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <DashboardCard
            title="HOD Queue"
            value={hodQueue.length}
            subtitle="Awaiting HOD decision"
            icon={<Clock className="h-5 w-5" />}
            accent="sky"
          />
          <DashboardCard
            title="Approved Apps"
            value={dashboard.kpis.approved_applications}
            subtitle="Locked with digital pass"
            icon={<CheckCircle2 className="h-5 w-5" />}
            accent="teal"
          />
          <DashboardCard
            title="Students Below 75%"
            value={dashboard.kpis.students_below_75}
            subtitle="Gatekeeper blocked"
            icon={<ShieldCheck className="h-5 w-5" />}
            accent="rose"
          />
          <DashboardCard
            title="Duplicate Alerts"
            value={dashboard.kpis.duplicate_document_alerts}
            subtitle="SHA-256 flagged docs"
            icon={<FileCheck className="h-5 w-5" />}
            accent="amber"
          />
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* HOD Approval Queue */}
        <div className="lg:col-span-7 glass-card p-6 space-y-4">
          <h2 className="font-display text-lg font-bold text-[#0F172A]">
            Pending HOD Approvals
          </h2>

          {loading ? (
            <p className="text-sm text-slate-500">Loading queue...</p>
          ) : hodQueue.length === 0 ? (
            <p className="rounded-xl bg-sky-50/50 p-6 text-center text-xs text-slate-500">
              No pending applications assigned to HOD right now.
            </p>
          ) : (
            hodQueue.map((req) => (
              <div
                key={req.app_id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-sky-100 bg-white p-4"
              >
                <div>
                  <span className="font-mono text-xs font-bold text-sky-700">{req.app_id}</span>
                  <p className="text-sm font-bold text-[#0F172A] mt-0.5">
                    {req.short_reason} ({req.student?.name})
                  </p>
                  <p className="text-xs text-slate-500">
                    {req.category} · {req.venue} · {req.date}
                  </p>
                </div>
                <Link to={`/review/${req.app_id}`} className="btn-primary text-xs">
                  Review & Decide
                </Link>
              </div>
            ))
          )}
        </div>

        {/* Category Analytics + Audit Chain Check */}
        <div className="lg:col-span-5 space-y-6">
          {dashboard && (
            <div className="glass-card p-6">
              <h2 className="font-display text-base font-bold text-[#0F172A] mb-3">
                Category-Wise Distribution
              </h2>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dashboard.charts.category_distribution}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E0F2FE" />
                    <XAxis dataKey="category" tick={{ fontSize: 10 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#0284C7" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          <div className="glass-card p-6 space-y-3">
            <h2 className="font-display text-base font-bold text-[#0F172A]">
              Verify Tamper-Evident Audit Chain
            </h2>
            <div className="flex gap-2">
              <input
                type="text"
                value={auditAppId}
                onChange={(e) => setAuditAppId(e.target.value)}
                placeholder="Application ID (e.g. PT-2026-0001)"
                className="input-light text-xs"
              />
              <button type="button" onClick={verifyChain} className="btn-teal text-xs shrink-0">
                Verify Chain
              </button>
            </div>
            {auditCheck && (
              <div
                className={`rounded-xl border p-3 text-xs ${
                  auditCheck.valid
                    ? 'border-teal-200 bg-teal-50 text-teal-900'
                    : 'border-rose-200 bg-rose-50 text-rose-900'
                }`}
              >
                <p className="font-bold">
                  {auditCheck.valid ? 'CHAIN INTACT' : 'TAMPERING DETECTED'} ({auditCheck.entries_checked} entries)
                </p>
                <p className="mt-1">{auditCheck.message}</p>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default HODDashboard;
