import React from 'react';
import { AlertTriangle, CheckCircle2 } from 'lucide-react';

interface EligibilityBadgeProps {
  percentage: number;
  eligible: boolean;
  warning?: string | null;
  showBanner?: boolean;
}

const EligibilityBadge: React.FC<EligibilityBadgeProps> = ({
  percentage,
  eligible,
  warning,
  showBanner = false,
}) => {
  return (
    <div className="space-y-3">
      <span
        className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${
          eligible
            ? 'border-teal-200 bg-teal-50 text-[#0D9488]'
            : 'border-rose-200 bg-rose-50 text-rose-700'
        }`}
      >
        {eligible ? (
          <CheckCircle2 className="h-3.5 w-3.5" />
        ) : (
          <AlertTriangle className="h-3.5 w-3.5" />
        )}
        {eligible ? `ELIGIBLE (${percentage.toFixed(1)}%)` : `NOT ELIGIBLE (${percentage.toFixed(1)}%)`}
      </span>

      {showBanner && !eligible && (
        <div className="flex items-start gap-3 rounded-2xl border border-rose-200 bg-rose-50/90 p-4 text-rose-900">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
          <div className="text-sm leading-relaxed">
            <p className="font-semibold text-rose-900">75% Attendance Gatekeeper Active</p>
            <p className="mt-1 text-rose-800">
              {warning ||
                `Your attendance is currently ${percentage.toFixed(
                  0
                )}%, which is below the mandatory 75% requirement. Routine permissions are blocked to encourage regular class attendance. Please attend your classes consistently and improve your attendance.`}
            </p>
          </div>
        </div>
      )}
    </div>
  );
};

export default EligibilityBadge;
