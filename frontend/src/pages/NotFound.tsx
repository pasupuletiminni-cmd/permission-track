import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, ShieldAlert } from 'lucide-react';

const NotFound: React.FC = () => {
  return (
    <div className="min-h-screen sky-gradient-hero flex items-center justify-center p-4">
      <div className="glass-card max-w-md w-full p-8 text-center space-y-4">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-sky-50 text-sky-600 border border-sky-200">
          <ShieldAlert className="h-7 w-7" />
        </div>
        <h1 className="font-display text-3xl font-extrabold text-[#0F172A]">404</h1>
        <p className="text-sm text-slate-600">
          The requested Permission Track page could not be found.
        </p>
        <Link to="/" className="btn-primary inline-flex">
          <ArrowLeft className="h-4 w-4" />
          Return Home
        </Link>
      </div>
    </div>
  );
};

export default NotFound;
