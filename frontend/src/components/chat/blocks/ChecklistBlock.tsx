import { useState } from 'react';

interface ChecklistItem {
  id: string;
  label: string;
  checked: boolean;
  meta?: string;
}

interface ChecklistBlockData {
  type: 'checklist';
  title?: string;
  items: ChecklistItem[];
  action_id?: string;
}

export function ChecklistBlock({
  block,
  onAction,
}: {
  block: ChecklistBlockData;
  onAction: (action: unknown) => void;
}) {
  const [items, setItems] = useState<ChecklistItem[]>(block.items);

  function toggle(id: string) {
    setItems((prev) =>
      prev.map((item) => (item.id === id ? { ...item, checked: !item.checked } : item))
    );
  }

  function handleConfirm() {
    const selected = items.filter((i) => i.checked).map((i) => i.id);
    onAction({ action_id: block.action_id, selected_ids: selected });
  }

  const anyChecked = items.some((i) => i.checked);

  return (
    <div className="rounded-xl border border-gray-200 bg-white overflow-hidden">
      {block.title && (
        <div className="px-4 py-3 border-b border-gray-200">
          <p className="text-sm font-semibold text-gray-900">{block.title}</p>
        </div>
      )}
      <ul className="flex flex-col divide-y divide-gray-100">
        {items.map((item) => (
          <li key={item.id}>
            <label className="flex items-start gap-3 px-4 py-3 cursor-pointer hover:bg-gray-50 transition-colors">
              <span className="mt-0.5 shrink-0">
                <input
                  type="checkbox"
                  checked={item.checked}
                  onChange={() => toggle(item.id)}
                  className="sr-only"
                />
                <span
                  className={`w-4 h-4 rounded border flex items-center justify-center transition-colors ${
                    item.checked
                      ? 'bg-emerald-600 border-emerald-600'
                      : 'bg-transparent border-gray-300'
                  }`}
                >
                  {item.checked && (
                    <svg className="w-2.5 h-2.5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={3}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 12.75l6 6 9-13.5" />
                    </svg>
                  )}
                </span>
              </span>
              <div className="flex-1 min-w-0">
                <p className={`text-sm ${item.checked ? 'text-emerald-700' : 'text-gray-700'}`}>
                  {item.label}
                </p>
                {item.meta && (
                  <p className="text-xs text-gray-500 mt-0.5">{item.meta}</p>
                )}
              </div>
            </label>
          </li>
        ))}
      </ul>
      {block.action_id && (
        <div className="px-4 py-3 border-t border-gray-200">
          <button
            onClick={handleConfirm}
            disabled={!anyChecked}
            className="px-4 py-2 text-sm font-medium bg-emerald-600 hover:bg-emerald-700 disabled:bg-gray-100 disabled:text-gray-400 text-white rounded-lg transition-colors"
          >
            Confirm Selected
          </button>
        </div>
      )}
    </div>
  );
}
