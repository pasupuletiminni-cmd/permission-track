import React, { useEffect, useState } from 'react';
import { ArrowRight, GitBranch, Plus, Save, Trash2 } from 'lucide-react';
import apiClient, { getErrorMessage } from '../api/client';

interface WorkflowItem {
  workflow_id: string;
  category: string;
  stages: string[];
  assigned_roles: string[];
  requires_document: boolean;
  one_time_pass: boolean;
}

const ROLE_OPTIONS = ['faculty', 'coordinator', 'hod', 'admin'];

const WorkflowBuilder: React.FC = () => {
  const [workflows, setWorkflows] = useState<WorkflowItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [newCategory, setNewCategory] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const loadWorkflows = async () => {
    const res = await apiClient.get<{ workflows: WorkflowItem[] }>('/admin/workflows');
    const list = res.data.workflows || [];
    setWorkflows(list);
    if (!selectedId && list.length > 0) setSelectedId(list[0].workflow_id);
  };

  useEffect(() => {
    loadWorkflows();
  }, []);

  const current = workflows.find((w) => w.workflow_id === selectedId) || null;

  const updateCurrent = (patch: Partial<WorkflowItem>) => {
    if (!current) return;
    setWorkflows((prev) =>
      prev.map((w) => (w.workflow_id === current.workflow_id ? { ...w, ...patch } : w))
    );
  };

  const addStage = () => {
    if (!current) return;
    updateCurrent({
      stages: [...current.stages, 'New Review Stage'],
      assigned_roles: [...current.assigned_roles, 'hod'],
    });
  };

  const removeStage = (idx: number) => {
    if (!current || current.stages.length <= 1) return;
    updateCurrent({
      stages: current.stages.filter((_, i) => i !== idx),
      assigned_roles: current.assigned_roles.filter((_, i) => i !== idx),
    });
  };

  const saveWorkflow = async () => {
    if (!current) return;
    setMsg(null);
    setErr(null);
    try {
      await apiClient.put(`/admin/workflows/${current.workflow_id}`, {
        stages: current.stages,
        assigned_roles: current.assigned_roles,
        requires_document: current.requires_document,
        one_time_pass: current.one_time_pass,
      });
      setMsg(`Saved approval pipeline for '${current.category}'.`);
      await loadWorkflows();
    } catch (e) {
      setErr(getErrorMessage(e, 'Failed to save workflow.'));
    }
  };

  const createCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCategory.trim()) return;
    setMsg(null);
    setErr(null);
    try {
      const res = await apiClient.post('/admin/workflows', {
        category: newCategory.trim(),
        stages: ['Coordinator Review', 'HOD Approval'],
        assigned_roles: ['faculty', 'hod'],
        requires_document: true,
        one_time_pass: true,
      });
      setNewCategory('');
      await loadWorkflows();
      setSelectedId(res.data.workflow.workflow_id);
      setMsg(`Created new workflow for '${res.data.workflow.category}'.`);
    } catch (e) {
      setErr(getErrorMessage(e, 'Failed to create workflow.'));
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-bold uppercase tracking-wider text-sky-700">
          Dynamic Workflow Engine (FSM)
        </p>
        <h1 className="mt-1 font-display text-2xl font-extrabold text-[#0F172A]">
          Visual Multi-Level Workflow Builder
        </h1>
        <p className="text-sm text-slate-600">
          Configure approval stages, reviewer roles, and mandatory document rules per permission category.
        </p>
      </div>

      {msg && (
        <div className="rounded-xl border border-teal-200 bg-teal-50 p-3.5 text-xs font-semibold text-teal-900">
          {msg}
        </div>
      )}
      {err && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs font-semibold text-rose-800">
          {err}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-4 space-y-4">
          <div className="glass-card p-4 space-y-2">
            <p className="text-xs font-bold uppercase text-slate-500 px-1">Permission Categories</p>
            {workflows.map((wf) => (
              <button
                key={wf.workflow_id}
                type="button"
                onClick={() => setSelectedId(wf.workflow_id)}
                className={`flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-left text-xs font-semibold transition ${
                  wf.workflow_id === selectedId
                    ? 'bg-sky-600 text-white shadow-xs'
                    : 'bg-sky-50/70 text-[#0F172A] hover:bg-sky-100'
                }`}
              >
                <span>{wf.category}</span>
                <span>{wf.stages.length} stages</span>
              </button>
            ))}
          </div>

          <form onSubmit={createCategory} className="glass-card p-4 space-y-2.5">
            <p className="text-xs font-bold text-[#0F172A]">Add Custom Category</p>
            <input
              type="text"
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value)}
              placeholder="e.g. Industrial Visit"
              className="input-light text-xs"
            />
            <button type="submit" className="btn-secondary w-full text-xs">
              <Plus className="h-3.5 w-3.5" /> Create Category Pipeline
            </button>
          </form>
        </div>

        <div className="lg:col-span-8">
          {current && (
            <div className="glass-card p-6 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-sky-100 pb-4">
                <div className="flex items-center gap-2.5">
                  <GitBranch className="h-5 w-5 text-sky-600" />
                  <div>
                    <h2 className="font-display text-lg font-bold text-[#0F172A]">
                      {current.category}
                    </h2>
                    <p className="text-xs text-slate-500">ID: {current.workflow_id}</p>
                  </div>
                </div>
                <button type="button" onClick={saveWorkflow} className="btn-primary text-xs">
                  <Save className="h-4 w-4" /> Save Pipeline
                </button>
              </div>

              {/* Visual Flow Preview */}
              <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-sky-100 bg-sky-50/60 p-4">
                {current.stages.map((st, idx) => (
                  <React.Fragment key={idx}>
                    <div className="rounded-xl border border-sky-200 bg-white px-3 py-2 text-xs shadow-xs">
                      <p className="font-bold text-[#0F172A]">{st}</p>
                      <p className="text-[11px] uppercase font-semibold text-sky-700">
                        Role: {current.assigned_roles[idx]}
                      </p>
                    </div>
                    {idx < current.stages.length - 1 && (
                      <ArrowRight className="h-4 w-4 text-sky-500 shrink-0" />
                    )}
                  </React.Fragment>
                ))}
              </div>

              {/* Stage Editor */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <p className="text-xs font-bold uppercase text-slate-500">Stage Configuration</p>
                  <button type="button" onClick={addStage} className="btn-secondary text-xs py-1.5 px-3">
                    <Plus className="h-3.5 w-3.5" /> Add Stage
                  </button>
                </div>

                {current.stages.map((st, idx) => (
                  <div
                    key={idx}
                    className="grid gap-2 sm:grid-cols-12 items-center rounded-xl border border-sky-100 bg-white p-3"
                  >
                    <span className="sm:col-span-1 font-mono text-xs font-bold text-sky-700">
                      #{idx + 1}
                    </span>
                    <input
                      type="text"
                      value={st}
                      onChange={(e) => {
                        const copy = [...current.stages];
                        copy[idx] = e.target.value;
                        updateCurrent({ stages: copy });
                      }}
                      className="input-light sm:col-span-6 py-2 text-xs"
                    />
                    <select
                      value={current.assigned_roles[idx]}
                      onChange={(e) => {
                        const copy = [...current.assigned_roles];
                        copy[idx] = e.target.value;
                        updateCurrent({ assigned_roles: copy });
                      }}
                      className="input-light sm:col-span-4 py-2 text-xs"
                    >
                      {ROLE_OPTIONS.map((r) => (
                        <option key={r} value={r}>
                          {r.toUpperCase()}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      onClick={() => removeStage(idx)}
                      disabled={current.stages.length <= 1}
                      className="sm:col-span-1 flex justify-center text-rose-500 hover:text-rose-700 disabled:opacity-30"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap gap-6 pt-2 border-t border-sky-100 text-xs font-semibold text-slate-700">
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={current.requires_document}
                    onChange={(e) => updateCurrent({ requires_document: e.target.checked })}
                    className="h-4 w-4 rounded border-sky-300 text-sky-600"
                  />
                  Mandatory Supporting Document
                </label>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={current.one_time_pass}
                    onChange={(e) => updateCurrent({ one_time_pass: e.target.checked })}
                    className="h-4 w-4 rounded border-sky-300 text-sky-600"
                  />
                  One-Time Pass Verification (Anti-Replay)
                </label>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default WorkflowBuilder;
