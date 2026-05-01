interface ActionButton {
  id: string;
  label: string;
  style?: 'primary' | 'secondary' | 'danger';
  data?: unknown;
}

interface ActionsBlockData {
  type: 'actions';
  buttons: ActionButton[];
}

function btnClass(style?: string) {
  switch (style) {
    case 'danger': return 'bg-red-50 hover:bg-red-100 border border-red-200 text-red-700';
    case 'secondary': return 'bg-white hover:bg-gray-50 border border-gray-300 text-gray-700';
    default: return 'bg-emerald-600 hover:bg-emerald-700 border border-emerald-600 text-white';
  }
}

export function ActionsBlock({
  block,
  onAction,
}: {
  block: ActionsBlockData;
  onAction: (action: unknown) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {block.buttons.map((btn) => (
        <button
          key={btn.id}
          onClick={() => onAction({ button_id: btn.id, data: btn.data })}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${btnClass(btn.style)}`}
        >
          {btn.label}
        </button>
      ))}
    </div>
  );
}
