import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  FileCheck2,
  GitBranch,
  KeyRound,
  RefreshCw,
  ShieldCheck,
  SlidersHorizontal,
  Upload,
  UserPlus,
  Users,
} from 'lucide-react';
import apiClient, { getErrorMessage } from '../api/client';
import DashboardCard from '../components/DashboardCard';

const PIE_COLORS = ['#0D9488', '#E11D48', '#0284C7', '#F59E0B'];

const AdminDashboard: React.FC = () => {
  const [dashboard, setDashboard] = useState<any>(null);
  const [users, setUsers] = useState<any[]>([]);
  const [invitations, setInvitations] = useState<any[]>([]);
  const [policy, setPolicy] = useState<any>(null);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [requests, setRequests] = useState<any[]>([]);
  const [activeTab, setActiveTab] = useState<'analytics' | 'users' | 'attendance' | 'policies' | 'audit'>('analytics');

  const [filterCategory, setFilterCategory] = useState('');
  const [filterStatus, setFilterStatus] = useState('');

  const [csvSummary, setCsvSummary] = useState<any>(null);
  const [csvError, setCsvError] = useState<string | null>(null);

  // User Provisioning
  const [newName, setNewName] = useState('');
  const [newEmail, setNewEmail] = useState('');
  const [newPass, setNewPass] = useState('Staff@1234');
  const [newRole, setNewRole] = useState('faculty');
  const [newDept, setNewDept] = useState('Computer Science & Engineering');
  const [userMsg, setUserMsg] = useState<string | null>(null);

  // Staff Invitation Form
  const [invRole, setInvRole] = useState('faculty');
  const [invDept, setInvDept] = useState('Computer Science & Engineering');
  const [invEmail, setInvEmail] = useState('');
  const [issuedInviteCode, setIssuedInviteCode] = useState<string | null>(null);

  // Policy msg
  const [policyMsg, setPolicyMsg] = useState<string | null>(null);

  // Audit Verification
  const [verifyAppId, setVerifyAppId] = useState('PT-2026-0001');
  const [verifyResult, setVerifyResult] = useState<any>(null);

  const loadAll = useCallback(async () => {
    const params: Record<string, string> = {};
    if (filterCategory) params.category = filterCategory;
    if (filterStatus) params.status = filterStatus;

    const [dashRes, usersRes, invRes, polRes, auditRes, reqRes] = await Promise.all([
      apiClient.get('/admin/dashboard', { params }),
      apiClient.get('/admin/users'),
      apiClient.get('/admin/invitations'),
      apiClient.get('/admin/policies'),
      apiClient.get('/audit'),
      apiClient.get('/requests'),
    ]);
    setDashboard(dashRes.data);
    setUsers(usersRes.data.users || []);
    setInvitations(invRes.data.invitations || []);
    setPolicy(polRes.data.policy);
    setAuditLogs(auditRes.data.logs || []);
    setRequests(reqRes.data.requests || []);
  }, [filterCategory, filterStatus]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleCsvUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setCsvError(null);
    setCsvSummary(null);
    const fd = new FormData();
    fd.append('file', file);
    try {
      const res = await apiClient.post('/attendance/import', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setCsvSummary(res.data);
      await loadAll();
    } catch (err) {
      setCsvError(getErrorMessage(err, 'CSV import failed.'));
    } finally {
      e.target.value = '';
    }
  };

  const handleErpSync = async () => {
    const res = await apiClient.post('/admin/attendance/sync');
    setCsvSummary({
      imported: res.data.records_refreshed,
      rejected_count: 0,
      source: res.data.note,
      synced_at: res.data.synced_at,
    });
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setUserMsg(null);
    try {
      const res = await apiClient.post('/admin/users', {
        full_name: newName,
        email: newEmail,
        password: newPass,
        role: newRole,
        department: newDept,
      });
      setUserMsg(`Created ${res.data.user.role} account for ${res.data.user.full_name}.`);
      setNewName('');
      setNewEmail('');
      await loadAll();
    } catch (err) {
      setUserMsg(getErrorMessage(err, 'Failed to create user.'));
    }
  };

  const handleCreateInvitation = async (e: React.FormEvent) => {
    e.preventDefault();
    setIssuedInviteCode(null);
    try {
      const res = await apiClient.post('/admin/invitations', {
        role: invRole,
        department: invDept,
        bound_email: invEmail.trim() || undefined,
      });
      setIssuedInviteCode(res.data.invitation.invitation_code);
      setInvEmail('');
      await loadAll();
    } catch (err) {
      setUserMsg(getErrorMessage(err, 'Failed to issue invitation code.'));
    }
  };

  const handleSavePolicy = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!policy) return;
    setPolicyMsg(null);
    try {
      const res = await apiClient.put('/admin/policies', {
        min_attendance_pct: Number(policy.min_attendance_pct),
        one_time_pass_default: Boolean(policy.one_time_pass_default),
        allow_entry_exit_tracking: Boolean(policy.allow_entry_exit_tracking),
        qr_token_ttl_seconds: Number(policy.qr_token_ttl_seconds),
      });
      setPolicy(res.data.policy);
      setPolicyMsg('Institutional policies saved.');
    } catch (err) {
      setPolicyMsg(getErrorMessage(err, 'Unable to update policy.'));
    }
  };

  const toggleUserStatus = async (userId: string, currentStatus: string) => {
    const next = currentStatus === 'active' ? 'suspended' : 'active';
    await apiClient.patch(`/admin/users/${userId}/status`, { account_status: next });
    await loadAll();
  };

  const handleVerifyAudit = async () => {
    const res = await apiClient.get(`/audit/${verifyAppId}/verify`);
    setVerifyResult(res.data);
  };

  if (!dashboard) {
    return <div className="glass-card p-10 text-center text-sm text-slate-500">Loading Admin Portal...</div>;
  }

  const { kpis, charts } = dashboard;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs font-bold uppercase tracking-wider text-sky-700">
            Campus Administration Portal
          </p>
          <h1 className="mt-1 font-display text-2xl font-extrabold text-[#0F172A]">
            Analytics, Governance & Operations
          </h1>
        </div>

        <Link to="/admin/workflows" className="btn-primary">
          <GitBranch className="h-4 w-4" />
          Open Workflow Builder
        </Link>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <DashboardCard
          title="Students / Faculty"
          value={`${kpis.total_students} / ${kpis.total_faculty}`}
          subtitle={`${kpis.students_below_75} student(s) below 75%`}
          icon={<Users className="h-5 w-5" />}
          accent="sky"
        />
        <DashboardCard
          title="Applications"
          value={kpis.total_applications}
          subtitle={`${kpis.pending_applications} pending · ${kpis.approved_applications} approved`}
          icon={<FileCheck2 className="h-5 w-5" />}
          accent="teal"
        />
        <DashboardCard
          title="Avg Approval Time"
          value={`${kpis.average_approval_hours}h`}
          subtitle={`${kpis.rejected_applications} rejected total`}
          icon={<Clock className="h-5 w-5" />}
          accent="sky"
        />
        <DashboardCard
          title="Duplicate Doc Alerts"
          value={kpis.duplicate_document_alerts}
          subtitle="SHA-256 hash matches"
          icon={<AlertTriangle className="h-5 w-5" />}
          accent="amber"
        />
      </div>

      <div className="flex flex-wrap gap-2 rounded-2xl border border-sky-100 bg-white p-2 shadow-xs">
        {[
          ['analytics', 'Analytics & Requests'],
          ['attendance', 'Attendance CSV & ERP Sync'],
          ['users', 'Users & Staff Invitations'],
          ['policies', 'Policy Configuration'],
          ['audit', 'Tamper-Evident Audit Chain'],
        ].map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setActiveTab(key as any)}
            className={`rounded-xl px-4 py-2 text-xs font-bold transition ${
              activeTab === key
                ? 'bg-sky-600 text-white shadow-xs'
                : 'text-slate-600 hover:bg-sky-50'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {activeTab === 'analytics' && (
        <div className="space-y-6">
          <div className="glass-card p-4 flex flex-wrap items-center gap-3">
            <span className="text-xs font-bold text-slate-600">Filters:</span>
            <select
              value={filterCategory}
              onChange={(e) => setFilterCategory(e.target.value)}
              className="input-light w-52 py-2 text-xs"
            >
              <option value="">All Categories</option>
              <option>Events and Hackathons</option>
              <option>Lab Access</option>
              <option>Equipment Requests</option>
              <option>Sports Activities</option>
              <option>Medical Reasons</option>
              <option>Academic Activities</option>
            </select>

            <select
              value={filterStatus}
              onChange={(e) => setFilterStatus(e.target.value)}
              className="input-light w-48 py-2 text-xs"
            >
              <option value="">All Statuses</option>
              <option>SUBMITTED</option>
              <option>UNDER_REVIEW</option>
              <option>INFO_REQUESTED</option>
              <option>APPROVED</option>
              <option>CHECKED_IN</option>
              <option>CHECKED_OUT</option>
              <option>REJECTED</option>
            </select>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <div className="glass-card p-6">
              <h3 className="font-display text-base font-bold text-[#0F172A] mb-4">
                Daily Permission Requests
              </h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={charts.daily_requests}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E0F2FE" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Line type="monotone" dataKey="count" stroke="#0284C7" strokeWidth={2.5} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="glass-card p-6">
              <h3 className="font-display text-base font-bold text-[#0F172A] mb-4">
                Category-Wise Distribution
              </h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={charts.category_distribution}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E0F2FE" />
                    <XAxis dataKey="category" tick={{ fontSize: 10 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#0D9488" radius={[8, 8, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="glass-card p-6">
              <h3 className="font-display text-base font-bold text-[#0F172A] mb-4">
                Approved vs Rejected vs Pending
              </h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={charts.approved_vs_rejected} dataKey="value" nameKey="name" outerRadius={85} label>
                      {charts.approved_vs_rejected.map((_: any, idx: number) => (
                        <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="glass-card p-6">
              <h3 className="font-display text-base font-bold text-[#0F172A] mb-4">
                Attendance Eligibility Distribution (75% Rule)
              </h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={charts.attendance_distribution} dataKey="value" nameKey="name" outerRadius={85} label>
                      <Cell fill="#0D9488" />
                      <Cell fill="#E11D48" />
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="glass-card p-6 overflow-x-auto">
            <h3 className="font-display text-base font-bold text-[#0F172A] mb-4">
              Recent Campus Applications
            </h3>
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-sky-100 text-slate-500">
                  <th className="pb-2.5">App ID</th>
                  <th className="pb-2.5">Student</th>
                  <th className="pb-2.5">Category</th>
                  <th className="pb-2.5">Venue & Date</th>
                  <th className="pb-2.5">Status</th>
                  <th className="pb-2.5">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-sky-50">
                {requests.slice(0, 10).map((r) => (
                  <tr key={r.app_id}>
                    <td className="py-3 font-mono font-bold text-sky-700">{r.app_id}</td>
                    <td className="py-3 font-medium text-[#0F172A]">{r.student?.full_name || r.student?.name}</td>
                    <td className="py-3">{r.category}</td>
                    <td className="py-3 text-slate-600">{r.venue} · {r.date}</td>
                    <td className="py-3 font-bold">{r.status}</td>
                    <td className="py-3">
                      <Link to={`/review/${r.app_id}`} className="text-sky-700 font-semibold hover:underline">
                        Inspect →
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === 'attendance' && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="glass-card p-6 space-y-4">
            <h2 className="font-display text-lg font-bold text-[#0F172A]">
              Upload Daily Attendance CSV
            </h2>
            <p className="text-xs text-slate-600">
              Required CSV columns: <code className="font-mono bg-sky-50 px-1.5 py-0.5 rounded">registration_number,present_days,total_days</code> (or <code className="font-mono bg-sky-50 px-1.5 py-0.5 rounded">roll_number</code> / <code className="font-mono bg-sky-50 px-1.5 py-0.5 rounded">student_id</code>).
            </p>

            <label className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-sky-200 bg-sky-50/50 p-8 hover:border-sky-400">
              <Upload className="h-8 w-8 text-sky-600" />
              <span className="mt-2 text-sm font-semibold text-[#0F172A]">Select Attendance CSV File</span>
              <input type="file" accept=".csv" onChange={handleCsvUpload} className="hidden" />
            </label>

            <button type="button" onClick={handleErpSync} className="btn-secondary w-full">
              <RefreshCw className="h-4 w-4" />
              Sync Simulated ERP Adapter Timestamp
            </button>

            {csvError && (
              <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                {csvError}
              </div>
            )}
            {csvSummary && (
              <div className="rounded-xl border border-teal-200 bg-teal-50 p-4 text-xs text-teal-900 space-y-1">
                <p className="font-bold">Import / Sync Complete</p>
                <p>Updated/Imported: {csvSummary.imported} · Rejected Rows: {csvSummary.rejected_count}</p>
                <p>Source: {csvSummary.source}</p>
              </div>
            )}
          </div>

          <div className="glass-card p-6 space-y-3">
            <h2 className="font-display text-lg font-bold text-[#0F172A]">Student Attendance Roster</h2>
            <div className="space-y-2">
              {users
                .filter((u) => u.role === 'student')
                .map((s) => (
                  <div
                    key={s.user_id}
                    className="flex items-center justify-between rounded-xl border border-sky-100 bg-sky-50/40 px-4 py-3 text-xs"
                  >
                    <div>
                      <p className="font-bold text-[#0F172A]">{s.full_name || s.name}</p>
                      <p className="text-slate-500">{s.registration_number || s.roll_number} · {s.department}</p>
                    </div>
                    <span
                      className={`rounded-full px-3 py-1 font-bold ${
                        s.eligibility?.eligible
                          ? 'bg-teal-50 text-[#0D9488] border border-teal-200'
                          : 'bg-rose-50 text-rose-700 border border-rose-200'
                      }`}
                    >
                      {s.eligibility?.attendance_pct?.toFixed(1)}% ({s.eligibility?.eligible ? 'Eligible' : 'Blocked'})
                    </span>
                  </div>
                ))}
            </div>
          </div>
        </div>
      )}

      {activeTab === 'users' && (
        <div className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-12">
            {/* Direct Provisioning */}
            <form onSubmit={handleCreateUser} className="lg:col-span-6 glass-card p-6 space-y-3">
              <div className="flex items-center gap-2">
                <UserPlus className="h-5 w-5 text-sky-600" />
                <h2 className="font-display text-base font-bold text-[#0F172A]">
                  Provision Staff / Student Account
                </h2>
              </div>
              {userMsg && (
                <div className="rounded-xl bg-sky-50 p-3 text-xs font-medium text-sky-900 border border-sky-200">
                  {userMsg}
                </div>
              )}
              <input type="text" required value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Full Name" className="input-light" />
              <input type="email" required value={newEmail} onChange={(e) => setNewEmail(e.target.value)} placeholder="Email Address" className="input-light" />
              <div className="grid grid-cols-2 gap-2">
                <select value={newRole} onChange={(e) => setNewRole(e.target.value)} className="input-light">
                  <option value="faculty">Faculty</option>
                  <option value="coordinator">Coordinator</option>
                  <option value="hod">HOD</option>
                  <option value="admin">Admin</option>
                  <option value="guard">Guard / Verifier</option>
                  <option value="student">Student</option>
                </select>
                <input type="password" required minLength={8} value={newPass} onChange={(e) => setNewPass(e.target.value)} placeholder="Strong Password" className="input-light" />
              </div>
              <input type="text" required value={newDept} onChange={(e) => setNewDept(e.target.value)} placeholder="Department" className="input-light" />
              <button type="submit" className="btn-primary w-full">Create User Account</button>
            </form>

            {/* Staff Invitation Code Generator */}
            <form onSubmit={handleCreateInvitation} className="lg:col-span-6 glass-card p-6 space-y-3">
              <div className="flex items-center gap-2">
                <KeyRound className="h-5 w-5 text-[#0D9488]" />
                <h2 className="font-display text-base font-bold text-[#0F172A]">
                  Issue Single-Use Staff Invitation Code
                </h2>
              </div>
              <p className="text-xs text-slate-600">
                Staff sign-up is strictly gated by admin-issued invitation codes bound to a role.
              </p>
              <div className="grid grid-cols-2 gap-2">
                <select value={invRole} onChange={(e) => setInvRole(e.target.value)} className="input-light">
                  <option value="faculty">Faculty</option>
                  <option value="coordinator">Coordinator</option>
                  <option value="hod">HOD</option>
                  <option value="admin">Admin</option>
                  <option value="guard">Guard / Verifier</option>
                </select>
                <input type="text" required value={invDept} onChange={(e) => setInvDept(e.target.value)} placeholder="Department" className="input-light" />
              </div>
              <input type="email" value={invEmail} onChange={(e) => setInvEmail(e.target.value)} placeholder="Restrict to Email (Optional)" className="input-light" />
              <button type="submit" className="btn-teal w-full">Generate Invitation Code</button>

              {issuedInviteCode && (
                <div className="rounded-xl border border-teal-200 bg-teal-50 p-3 text-xs text-teal-950">
                  <p className="font-bold">Single-Use Invitation Code Generated:</p>
                  <p className="mt-1 font-mono text-sm font-extrabold">{issuedInviteCode}</p>
                </div>
              )}

              {invitations.length > 0 && (
                <div className="pt-2 border-t border-sky-100 space-y-1.5 max-h-36 overflow-y-auto text-xs">
                  {invitations.slice(0, 5).map((inv) => (
                    <div key={inv.invitation_id} className="flex items-center justify-between text-slate-600">
                      <span className="font-mono">{inv.invitation_id} ({inv.role})</span>
                      <span className={inv.used ? 'text-slate-400' : 'text-[#0D9488] font-semibold'}>
                        {inv.used ? 'USED' : 'ACTIVE'}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </form>
          </div>

          <div className="glass-card p-6 space-y-3 overflow-x-auto">
            <h2 className="font-display text-base font-bold text-[#0F172A]">All Campus Users</h2>
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-sky-100 text-slate-500">
                  <th className="pb-2">Name</th>
                  <th className="pb-2">Role</th>
                  <th className="pb-2">Identifier</th>
                  <th className="pb-2">Verified</th>
                  <th className="pb-2">Status</th>
                  <th className="pb-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-sky-50">
                {users.map((u) => (
                  <tr key={u.user_id}>
                    <td className="py-2.5 font-semibold text-[#0F172A]">{u.full_name || u.name}</td>
                    <td className="py-2.5 uppercase font-bold text-sky-700">{u.role}</td>
                    <td className="py-2.5 text-slate-600">{u.registration_number || u.employee_id || u.email}</td>
                    <td className="py-2.5">{u.email_verified ? 'Yes' : 'No'}</td>
                    <td className="py-2.5">{u.account_status}</td>
                    <td className="py-2.5">
                      <button
                        type="button"
                        onClick={() => toggleUserStatus(u.user_id, u.account_status)}
                        className="text-sky-700 font-semibold hover:underline"
                      >
                        {u.account_status === 'active' ? 'Suspend' : 'Activate'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === 'policies' && policy && (
        <form onSubmit={handleSavePolicy} className="glass-card max-w-2xl p-6 space-y-4">
          <div className="flex items-center gap-2">
            <SlidersHorizontal className="h-5 w-5 text-sky-600" />
            <h2 className="font-display text-lg font-bold text-[#0F172A]">
              Institutional Policy Configuration
            </h2>
          </div>

          {policyMsg && (
            <div className="rounded-xl border border-teal-200 bg-teal-50 p-3 text-xs font-semibold text-teal-900">
              {policyMsg}
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2 text-xs">
            <div>
              <label className="block font-semibold text-slate-700 mb-1">
                Minimum Attendance Threshold (%)
              </label>
              <input
                type="number"
                min={75}
                max={95}
                step={0.5}
                value={policy.min_attendance_pct}
                onChange={(e) => setPolicy({ ...policy, min_attendance_pct: e.target.value })}
                className="input-light"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">
                Signed QR Token Lifetime (Seconds)
              </label>
              <input
                type="number"
                min={30}
                max={600}
                value={policy.qr_token_ttl_seconds}
                onChange={(e) => setPolicy({ ...policy, qr_token_ttl_seconds: e.target.value })}
                className="input-light"
              />
            </div>
          </div>

          <div className="flex flex-wrap gap-6 text-xs font-semibold text-slate-700">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={policy.one_time_pass_default}
                onChange={(e) => setPolicy({ ...policy, one_time_pass_default: e.target.checked })}
                className="h-4 w-4 rounded border-sky-300 text-sky-600"
              />
              Enforce One-Time Entry Verification by Default
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={policy.allow_entry_exit_tracking}
                onChange={(e) => setPolicy({ ...policy, allow_entry_exit_tracking: e.target.checked })}
                className="h-4 w-4 rounded border-sky-300 text-sky-600"
              />
              Enable Guard Entry & Exit Tracking
            </label>
          </div>

          <button type="submit" className="btn-primary text-xs">
            Save Policy Settings
          </button>
        </form>
      )}

      {activeTab === 'audit' && (
        <div className="space-y-6">
          <div className="glass-card p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-display text-lg font-bold text-[#0F172A]">
                  Verify Audit Chain Integrity (SHA-256)
                </h2>
                <p className="text-xs text-slate-500">
                  Recalculates SHA-256 linkage across every log entry. Tamper-evident chain (not immutable under full DB compromise).
                </p>
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={verifyAppId}
                  onChange={(e) => setVerifyAppId(e.target.value)}
                  placeholder="PT-2026-0001 or SYSTEM"
                  className="input-light w-48 py-2 text-xs"
                />
                <button type="button" onClick={handleVerifyAudit} className="btn-teal text-xs">
                  <ShieldCheck className="h-4 w-4" />
                  Verify Integrity
                </button>
              </div>
            </div>

            {verifyResult && (
              <div
                className={`rounded-2xl border p-4 text-xs ${
                  verifyResult.valid
                    ? 'border-teal-200 bg-teal-50 text-teal-900'
                    : 'border-rose-200 bg-rose-50 text-rose-900'
                }`}
              >
                <p className="font-bold flex items-center gap-1.5">
                  <CheckCircle2 className="h-4 w-4" />
                  {verifyResult.valid ? 'INTEGRITY VERIFIED' : 'CHAIN TAMPERING DETECTED'} —{' '}
                  {verifyResult.entries_checked} entries checked
                </p>
                <p className="mt-1">{verifyResult.message}</p>
              </div>
            )}
          </div>

          <div className="glass-card p-6 overflow-x-auto">
            <h3 className="font-display text-base font-bold text-[#0F172A] mb-3">
              Tamper-Evident Audit Log Stream
            </h3>
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-sky-100 text-slate-500">
                  <th className="pb-2">Seq</th>
                  <th className="pb-2">App ID</th>
                  <th className="pb-2">Action</th>
                  <th className="pb-2">Actor</th>
                  <th className="pb-2">Curr Hash</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-sky-50">
                {auditLogs.slice(0, 25).map((log) => (
                  <tr key={log.log_id}>
                    <td className="py-2 font-mono">{log.sequence}</td>
                    <td className="py-2 font-mono font-bold text-sky-700">{log.app_id}</td>
                    <td className="py-2 font-semibold">{log.action}</td>
                    <td className="py-2 text-slate-600">{log.actor_id}</td>
                    <td className="py-2 font-mono text-[11px] text-slate-500">
                      {log.curr_hash.slice(0, 20)}...
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};

export default AdminDashboard;
