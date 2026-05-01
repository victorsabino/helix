interface PatientContextBlockData {
  type: 'patient_context';
  patient: {
    id?: number;
    name: string;
    mrn?: string;
    variants_count?: number;
    medications_count?: number;
    alerts_count?: number;
  };
}

export function PatientContextBlock({ block }: { block: PatientContextBlockData }) {
  const { patient } = block;
  return (
    <div className="rounded-xl border border-blue-200 bg-blue-50 p-4 flex items-start gap-4">
      <div className="w-9 h-9 rounded-full bg-blue-100 border border-blue-200 flex items-center justify-center shrink-0">
        <svg className="w-4 h-4 text-blue-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0A17.933 17.933 0 0112 21.75c-2.676 0-5.216-.584-7.499-1.632z" />
        </svg>
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 mb-1">
          <p className="text-sm font-semibold text-gray-900">{patient.name}</p>
          {patient.mrn && (
            <span className="font-mono text-xs text-blue-700 bg-blue-100 px-1.5 py-0.5 rounded">
              {patient.mrn}
            </span>
          )}
        </div>
        <div className="flex gap-4 text-xs text-gray-500">
          {patient.variants_count !== undefined && (
            <span><span className="text-gray-900 font-semibold">{patient.variants_count}</span> variants</span>
          )}
          {patient.medications_count !== undefined && (
            <span><span className="text-gray-900 font-semibold">{patient.medications_count}</span> medications</span>
          )}
          {patient.alerts_count !== undefined && patient.alerts_count > 0 && (
            <span><span className="text-red-400 font-semibold">{patient.alerts_count}</span> alerts</span>
          )}
        </div>
      </div>
      {patient.id && (
        <a
          href={`/patients/${patient.id}`}
          className="shrink-0 text-xs text-blue-600 hover:text-blue-700 underline underline-offset-2"
        >
          View profile →
        </a>
      )}
    </div>
  );
}
