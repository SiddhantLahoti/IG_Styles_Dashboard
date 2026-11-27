import React from 'react';

export default function ShortlistAllConfirmModal({
  isOpen,
  totalToAdd = 0,
  existingCount = 0,
  onClose,
  onConfirm,
}) {
  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-xl max-w-sm w-full p-5 shadow-2xl border border-slate-200 space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="space-y-1.5">
          <h3 className="text-base font-bold text-slate-900">
            Shortlist All Filtered Results?
          </h3>
          <p className="text-xs text-slate-600 leading-relaxed">
            You are about to add{' '}
            <span className="font-bold text-indigo-700">
              {totalToAdd.toLocaleString()}
            </span>{' '}
            filtered designs to your shortlist
            {existingCount > 0 ? (
              <>
                {' '}
                (you currently have{' '}
                <span className="font-bold text-slate-800">
                  {existingCount.toLocaleString()}
                </span>{' '}
                shortlisted)
              </>
            ) : (
              ''
            )}
            . Do you want to continue?
          </p>
        </div>

        <div className="flex justify-end gap-2 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="px-3.5 py-1.5 text-xs font-semibold text-slate-600 bg-slate-100 hover:bg-slate-200 rounded-lg transition-colors cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className="px-3.5 py-1.5 text-xs font-bold text-white bg-indigo-600 hover:bg-indigo-700 rounded-lg shadow-xs transition-colors cursor-pointer"
          >
            Yes, Shortlist All
          </button>
        </div>
      </div>
    </div>
  );
}