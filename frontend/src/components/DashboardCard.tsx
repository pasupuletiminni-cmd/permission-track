import React from 'react';

interface DashboardCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon: React.ReactNode;
  accent?: 'sky' | 'teal' | 'amber' | 'rose';
}

const ACCENT_CLASSES: Record<string, string> = {
  sky: 'bg-sky-50 text-sky-600 border-sky-200',
  teal: 'bg-teal-50 text-[#0D9488] border-teal-200',
  amber: 'bg-amber-50 text-amber-600 border-amber-200',
  rose: 'bg-rose-50 text-rose-600 border-rose-200',
};

const DashboardCard: React.FC<DashboardCardProps> = ({
  title,
  value,
  subtitle,
  icon,
  accent = 'sky',
}) => {
  return (
    <div className="glass-card p-5 hover:border-sky-200">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">{title}</p>
          <p className="mt-2 font-display text-2xl font-bold text-[#0F172A]">{value}</p>
          {subtitle && <p className="mt-1 text-xs text-slate-500">{subtitle}</p>}
        </div>
        <div
          className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border ${
            ACCENT_CLASSES[accent] || ACCENT_CLASSES.sky
          }`}
        >
          {icon}
        </div>
      </div>
    </div>
  );
};

export default DashboardCard;
