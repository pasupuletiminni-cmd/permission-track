import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Bot, CalendarCheck, CheckCircle2, Clock, Database, XCircle } from 'lucide-react';
import apiClient from '../api/client';
import DashboardCard from '../components/DashboardCard';
import EligibilityBadge from '../components/EligibilityBadge';
import { EligibilityInfo } from '../context/AuthContext';

interface AdviceData {
  attendance_pct: number;
  minimum_required: number;
  eligible: boolean;
  advice: string;
  classes_needed_for_75: number;
  safe_skip_margin: number;
}

const AttendanceDashboard: React.FC = () => {
  const [data, setData] = useState<EligibilityInfo | null>(null);
  const [advice, setAdvice] = useState<AdviceData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      try {
        const [attRes, advRes] = await Promise.all([
          apiClient.get<EligibilityInfo>('/attendance/me'),
          apiClient.post<AdviceData>('/ai/attendance-advice', {}),
        ]);
        setData(attRes.data);
        setAdvice(advRes.data);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  if (loading || !data) {
    return <div className="glass-card p-10 text-center text-sm text-slate-500">Loading attendance analytics...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-extrabold text-[#0F172A]">
            Attendance & Eligibility Gatekeeper
          </h1>
          <p className="text-sm text-slate-600">
            Mandatory 75% requirement checked directly from verified backend records.
          </p>
        </div>

        <span className="inline-flex items-center gap-2 rounded-full border border-sky-200 bg-sky-50 px-3.5 py-1.5 text-xs font-semibold text-sky-800">
          <Database className="h-3.5 w-3.5 text-sky-600" />
          {data.source}
        </span>
      </div>

      <EligibilityBadge
        percentage={data.attendance_pct}
        eligible={data.eligible}
        warning={data.warning}
        showBanner
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <DashboardCard
          title="Overall Percentage"
          value={`${data.attendance_pct.toFixed(1)}%`}
          subtitle="Minimum required: 75.0%"
          icon={<CalendarCheck className="h-5 w-5" />}
          accent={data.eligible ? 'teal' : 'rose'}
        />
        <DashboardCard
          title="Classes Attended"
          value={data.present_days}
          subtitle={`Out of ${data.total_days} conducted`}
          icon={<CheckCircle2 className="h-5 w-5" />}
          accent="sky"
        />
        <DashboardCard
          title="Classes Missed"
          value={data.missed_days}
          subtitle="Recorded absences"
          icon={<XCircle className="h-5 w-5" />}
          accent="amber"
        />
        <DashboardCard
          title="Last Synced"
          value={new Date(data.last_synced_at).toLocaleDateString()}
          subtitle={new Date(data.last_synced_at).toLocaleTimeString()}
          icon={<Clock className="h-5 w-5" />}
          accent="sky"
        />
      </div>

      {/* Progress Bar + AGENTIX Advice */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-7 glass-card p-6">
          <h2 className="font-display text-lg font-bold text-[#0F172A]">
            Subject-Wise Attendance Breakdown
          </h2>
          <p className="text-xs text-slate-500 mb-4">Dashed line shows the 75% campus threshold.</p>

          {data.subjects && data.subjects.length > 0 ? (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.subjects}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E0F2FE" />
                  <XAxis dataKey="subject_code" tick={{ fontSize: 12, fill: '#475569' }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 12, fill: '#475569' }} />
                  <Tooltip />
                  <ReferenceLine y={75} stroke="#0D9488" strokeDasharray="4 4" />
                  <Bar dataKey="percentage" fill="#0284C7" radius={[8, 8, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="text-sm text-slate-500 py-10 text-center">
              No subject-level breakdown synced yet.
            </p>
          )}
        </div>

        <div className="lg:col-span-5 glass-card p-6 space-y-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-sky-600 text-white">
              <Bot className="h-5 w-5" />
            </div>
            <div>
              <h2 className="font-display text-base font-bold text-[#0F172A]">
                AGENTIX Attendance Advisor
              </h2>
              <p className="text-xs text-slate-500">Advisory projection only — cannot alter attendance.</p>
            </div>
          </div>

          {advice && (
            <div className="space-y-3">
              <div className="rounded-2xl border border-sky-100 bg-sky-50/70 p-4 text-sm text-slate-800 leading-relaxed">
                {advice.advice}
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="rounded-xl border border-sky-100 bg-white p-3">
                  <p className="text-slate-500 font-semibold">Classes Needed for 75%</p>
                  <p className="mt-1 font-display text-xl font-bold text-[#0F172A]">
                    {advice.classes_needed_for_75}
                  </p>
                </div>
                <div className="rounded-xl border border-sky-100 bg-white p-3">
                  <p className="text-slate-500 font-semibold">Safe Skip Buffer</p>
                  <p className="mt-1 font-display text-xl font-bold text-[#0D9488]">
                    {advice.safe_skip_margin}
                  </p>
                </div>
              </div>
            </div>
          )}

          {data.subjects && data.subjects.length > 0 && (
            <div className="pt-2 border-t border-sky-100 space-y-2">
              {data.subjects.map((subj) => (
                <div key={subj.subject_code} className="flex items-center justify-between text-xs">
                  <span className="font-medium text-slate-700">
                    {subj.subject_code} · {subj.subject_name}
                  </span>
                  <span
                    className={`font-bold ${
                      subj.percentage >= 75 ? 'text-[#0D9488]' : 'text-rose-600'
                    }`}
                  >
                    {subj.attended}/{subj.total} ({subj.percentage.toFixed(1)}%)
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default AttendanceDashboard;
