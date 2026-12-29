import React from 'react';
import { Building2, Mail, ShieldCheck, User } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const Profile: React.FC = () => {
  const { user } = useAuth();
  if (!user) return null;

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="font-display text-2xl font-extrabold text-[#0F172A]">Account Profile</h1>
        <p className="text-sm text-slate-600">Verified campus identity and RBAC role assignment.</p>
      </div>

      <div className="glass-card p-6 space-y-6">
        <div className="flex flex-wrap items-center gap-4 border-b border-sky-100 pb-5">
          <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-sky-500 to-blue-600 font-display text-xl font-bold text-white shadow-sm">
            {user.name.slice(0, 2).toUpperCase()}
          </div>
          <div>
            <h2 className="font-display text-xl font-bold text-[#0F172A]">{user.name}</h2>
            <span className="mt-1 inline-flex items-center gap-1.5 rounded-full border border-sky-200 bg-sky-50 px-3 py-0.5 text-xs font-bold uppercase text-sky-800">
              <ShieldCheck className="h-3.5 w-3.5 text-sky-600" />
              {user.role}
            </span>
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 text-sm">
          <div className="rounded-xl border border-sky-100 bg-sky-50/50 p-4">
            <p className="text-xs font-semibold text-slate-500 flex items-center gap-1.5">
              <Mail className="h-3.5 w-3.5 text-sky-600" /> Email Address
            </p>
            <p className="mt-1 font-semibold text-[#0F172A]">{user.email}</p>
          </div>

          <div className="rounded-xl border border-sky-100 bg-sky-50/50 p-4">
            <p className="text-xs font-semibold text-slate-500 flex items-center gap-1.5">
              <User className="h-3.5 w-3.5 text-sky-600" /> Campus Identifier
            </p>
            <p className="mt-1 font-semibold text-[#0F172A]">
              {user.roll_number || user.employee_id || user.user_id}
            </p>
          </div>

          <div className="rounded-xl border border-sky-100 bg-sky-50/50 p-4">
            <p className="text-xs font-semibold text-slate-500 flex items-center gap-1.5">
              <Building2 className="h-3.5 w-3.5 text-sky-600" /> Department
            </p>
            <p className="mt-1 font-semibold text-[#0F172A]">{user.department}</p>
          </div>

          <div className="rounded-xl border border-sky-100 bg-sky-50/50 p-4">
            <p className="text-xs font-semibold text-slate-500">Account Status</p>
            <p className="mt-1 font-semibold uppercase text-[#0D9488]">{user.account_status}</p>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Profile;
