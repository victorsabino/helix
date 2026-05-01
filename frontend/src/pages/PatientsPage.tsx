import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { listPatients, createPatient, addVariant, addMedication, checkInteractions } from '../api/client';

// ─── Types ───────────────────────────────────────────────────────────────────

interface Patient {
  id: string;
  name: string;
  dob?: string;
  mrn?: string;
  variant_count?: number;
  medication_count?: number;
  alert_count?: number;
  created_at?: string;
}

// ─── Icons ───────────────────────────────────────────────────────────────────

function PlusIcon() {
  return (
    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
    </svg>
  );
}

// ─── Guided Create Flow ──────────────────────────────────────────────────────

interface CreateFlowProps {
  onDone: (patientId: string) => void;
  onCancel: () => void;
}

function CreateFlow({ onDone, onCancel }: CreateFlowProps) {
  const [step, setStep] = useState(1);
  const [saving, setSaving] = useState(false);
  const [patientId, setPatientId] = useState<string | null>(null);

  // Step 1: Basic info
  const [name, setName] = useState('');
  const [dob, setDob] = useState('');
  const [mrn, setMrn] = useState('');
  const [sex, setSex] = useState('');
  const [weight, setWeight] = useState('');

  // Step 2: Medications
  const [meds, setMeds] = useState<Array<{ drug: string; dose: string; freq: string }>>([
    { drug: '', dose: '', freq: '' },
  ]);

  // Step 3: Genetic variants
  const [variants, setVariants] = useState<Array<{ gene: string; variant: string; phenotype: string }>>([
    { gene: '', variant: '', phenotype: '' },
  ]);

  async function handleStep1() {
    if (!name.trim()) return;
    setSaving(true);
    try {
      const patient = await createPatient({ name, dob: dob || undefined, mrn: mrn || undefined });
      setPatientId(String(patient.id));
      setStep(2);
    } catch (e) {
      console.error(e);
    } finally {
      setSaving(false);
    }
  }

  async function handleStep2() {
    if (!patientId) return;
    setSaving(true);
    try {
      for (const med of meds) {
        if (med.drug.trim()) {
          await addMedication(patientId, {
            drug_name: med.drug.trim(),
            dose: med.dose || undefined,
            frequency: med.freq || undefined,
          });
        }
      }
      setStep(3);
    } catch (e) {
      console.error(e);
    } finally {
      setSaving(false);
    }
  }

  async function handleStep3() {
    if (!patientId) return;
    setSaving(true);
    try {
      for (const v of variants) {
        if (v.gene.trim() && v.variant.trim()) {
          await addVariant(patientId, {
            gene: v.gene.trim(),
            variant: v.variant.trim(),
            phenotype: v.phenotype || undefined,
          });
        }
      }
      // Auto-check interactions
      await checkInteractions(patientId);
      onDone(patientId);
    } catch (e) {
      console.error(e);
    } finally {
      setSaving(false);
    }
  }

  function addMedRow() {
    setMeds([...meds, { drug: '', dose: '', freq: '' }]);
  }

  function updateMed(i: number, field: string, value: string) {
    setMeds(meds.map((m, idx) => idx === i ? { ...m, [field]: value } : m));
  }

  function addVariantRow() {
    setVariants([...variants, { gene: '', variant: '', phenotype: '' }]);
  }

  function updateVariant(i: number, field: string, value: string) {
    setVariants(variants.map((v, idx) => idx === i ? { ...v, [field]: value } : v));
  }

  const inputCls = "w-full bg-white border border-gray-300 rounded-lg px-3 py-2 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500/20";

  return (
    <div className="bg-white border border-gray-200 rounded-xl shadow-sm overflow-hidden">
      {/* Progress bar */}
      <div className="flex border-b border-gray-100">
        {[
          { n: 1, label: 'Patient Info' },
          { n: 2, label: 'Medications' },
          { n: 3, label: 'Genetics' },
        ].map((s) => (
          <div
            key={s.n}
            className={`flex-1 px-4 py-3 text-xs font-medium text-center border-b-2 transition-colors ${
              step === s.n
                ? 'border-emerald-500 text-emerald-700 bg-emerald-50/50'
                : step > s.n
                ? 'border-emerald-500 text-emerald-600 bg-emerald-50/30'
                : 'border-transparent text-gray-400'
            }`}
          >
            <span className={`inline-flex items-center justify-center w-5 h-5 rounded-full text-[10px] font-bold mr-1.5 ${
              step > s.n ? 'bg-emerald-100 text-emerald-700' : step === s.n ? 'bg-emerald-100 text-emerald-700' : 'bg-gray-100 text-gray-400'
            }`}>
              {step > s.n ? '✓' : s.n}
            </span>
            {s.label}
          </div>
        ))}
      </div>

      <div className="p-5">
        {/* Step 1: Patient Info */}
        {step === 1 && (
          <div className="space-y-4">
            <div>
              <p className="text-sm text-gray-600 mb-4">Start with the patient's basic information. You can add medications and genetic data next.</p>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="col-span-2">
                <label className="block text-xs font-medium text-gray-700 mb-1">Full Name *</label>
                <input type="text" value={name} onChange={(e) => setName(e.target.value)} placeholder="Jane Smith" required className={inputCls} autoFocus />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Date of Birth</label>
                <input type="date" value={dob} onChange={(e) => setDob(e.target.value)} className={inputCls} />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">MRN</label>
                <input type="text" value={mrn} onChange={(e) => setMrn(e.target.value)} placeholder="MRN-12345" className={inputCls} />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Sex</label>
                <select value={sex} onChange={(e) => setSex(e.target.value)} className={inputCls}>
                  <option value="">Select...</option>
                  <option value="female">Female</option>
                  <option value="male">Male</option>
                  <option value="other">Other</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Weight (kg)</label>
                <input type="number" value={weight} onChange={(e) => setWeight(e.target.value)} placeholder="70" className={inputCls} />
              </div>
            </div>
          </div>
        )}

        {/* Step 2: Medications */}
        {step === 2 && (
          <div className="space-y-4">
            <div>
              <p className="text-sm text-gray-600 mb-1">What medications is the patient currently taking?</p>
              <p className="text-xs text-gray-400">We'll check these against their genetic profile for interactions.</p>
            </div>
            <div className="space-y-2">
              {meds.map((med, i) => (
                <div key={i} className="grid grid-cols-12 gap-2">
                  <div className="col-span-5">
                    {i === 0 && <label className="block text-xs font-medium text-gray-700 mb-1">Drug name</label>}
                    <input type="text" value={med.drug} onChange={(e) => updateMed(i, 'drug', e.target.value)} placeholder="e.g. codeine" className={inputCls} autoFocus={i === 0} />
                  </div>
                  <div className="col-span-3">
                    {i === 0 && <label className="block text-xs font-medium text-gray-700 mb-1">Dose</label>}
                    <input type="text" value={med.dose} onChange={(e) => updateMed(i, 'dose', e.target.value)} placeholder="30mg" className={inputCls} />
                  </div>
                  <div className="col-span-3">
                    {i === 0 && <label className="block text-xs font-medium text-gray-700 mb-1">Frequency</label>}
                    <input type="text" value={med.freq} onChange={(e) => updateMed(i, 'freq', e.target.value)} placeholder="TID" className={inputCls} />
                  </div>
                  <div className="col-span-1 flex items-end pb-1">
                    {i > 0 && (
                      <button type="button" onClick={() => setMeds(meds.filter((_, idx) => idx !== i))} className="text-gray-300 hover:text-red-500 transition-colors p-1">
                        <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                          <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                        </svg>
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
            <button type="button" onClick={addMedRow} className="text-xs text-emerald-600 hover:text-emerald-700 font-medium flex items-center gap-1">
              <PlusIcon /> Add another medication
            </button>
          </div>
        )}

        {/* Step 3: Genetic Variants */}
        {step === 3 && (
          <div className="space-y-4">
            <div>
              <p className="text-sm text-gray-600 mb-1">Enter known genetic variants from the patient's pharmacogenomic test.</p>
              <p className="text-xs text-gray-400">You can also upload a genetic test report later from the patient profile.</p>
            </div>
            <div className="space-y-2">
              {variants.map((v, i) => (
                <div key={i} className="grid grid-cols-12 gap-2">
                  <div className="col-span-3">
                    {i === 0 && <label className="block text-xs font-medium text-gray-700 mb-1">Gene</label>}
                    <input type="text" value={v.gene} onChange={(e) => updateVariant(i, 'gene', e.target.value)} placeholder="CYP2D6" className={`${inputCls} font-mono`} autoFocus={i === 0} />
                  </div>
                  <div className="col-span-4">
                    {i === 0 && <label className="block text-xs font-medium text-gray-700 mb-1">Variant / Diplotype</label>}
                    <input type="text" value={v.variant} onChange={(e) => updateVariant(i, 'variant', e.target.value)} placeholder="*4/*4" className={`${inputCls} font-mono`} />
                  </div>
                  <div className="col-span-4">
                    {i === 0 && <label className="block text-xs font-medium text-gray-700 mb-1">Phenotype</label>}
                    <select value={v.phenotype} onChange={(e) => updateVariant(i, 'phenotype', e.target.value)} className={inputCls}>
                      <option value="">Select...</option>
                      <option value="Poor Metabolizer">Poor Metabolizer</option>
                      <option value="Intermediate Metabolizer">Intermediate Metabolizer</option>
                      <option value="Normal Metabolizer">Normal Metabolizer</option>
                      <option value="Rapid Metabolizer">Rapid Metabolizer</option>
                      <option value="Ultrarapid Metabolizer">Ultrarapid Metabolizer</option>
                    </select>
                  </div>
                  <div className="col-span-1 flex items-end pb-1">
                    {i > 0 && (
                      <button type="button" onClick={() => setVariants(variants.filter((_, idx) => idx !== i))} className="text-gray-300 hover:text-red-500 transition-colors p-1">
                        <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                          <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                        </svg>
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
            <button type="button" onClick={addVariantRow} className="text-xs text-emerald-600 hover:text-emerald-700 font-medium flex items-center gap-1">
              <PlusIcon /> Add another variant
            </button>
          </div>
        )}

        {/* Navigation */}
        <div className="flex items-center justify-between mt-6 pt-4 border-t border-gray-100">
          <button
            type="button"
            onClick={step === 1 ? onCancel : () => setStep(step - 1)}
            className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700 rounded-lg hover:bg-gray-50 transition-colors"
          >
            {step === 1 ? 'Cancel' : 'Back'}
          </button>
          <div className="flex gap-2">
            {step === 2 && (
              <button type="button" onClick={() => setStep(3)} className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700 rounded-lg hover:bg-gray-50 transition-colors">
                Skip
              </button>
            )}
            {step === 3 && (
              <button type="button" onClick={() => patientId && onDone(patientId)} className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700 rounded-lg hover:bg-gray-50 transition-colors">
                Skip
              </button>
            )}
            <button
              type="button"
              onClick={step === 1 ? handleStep1 : step === 2 ? handleStep2 : handleStep3}
              disabled={saving || (step === 1 && !name.trim())}
              className="px-5 py-2 text-sm font-medium bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white rounded-lg transition-colors"
            >
              {saving ? 'Saving...' : step === 3 ? 'Finish & Check Interactions' : 'Continue'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

// ─── Page ────────────────────────────────────────────────────────────────────

export function PatientsPage() {
  const navigate = useNavigate();
  const [patients, setPatients] = useState<Patient[]>([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await listPatients();
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const raw = data as any;
      setPatients(Array.isArray(raw) ? raw : raw.patients ?? []);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const filtered = patients.filter((p) => {
    const q = search.toLowerCase();
    return !q || p.name.toLowerCase().includes(q) || (p.mrn ?? '').toLowerCase().includes(q);
  });

  return (
    <div className="flex flex-col h-full">
      <div className="border-b border-gray-200 px-6 py-4 flex items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold text-gray-900">Patients</h1>
          <p className="text-xs text-gray-500">{patients.length} patient{patients.length !== 1 ? 's' : ''}</p>
        </div>
        {!showCreate && (
          <button onClick={() => setShowCreate(true)} className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg transition-colors">
            <PlusIcon /> New Patient
          </button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto">
        <div className="max-w-3xl mx-auto p-6 space-y-4">
          {showCreate && (
            <CreateFlow
              onDone={(id) => {
                setShowCreate(false);
                load();
                navigate(`/patients/${id}`);
              }}
              onCancel={() => setShowCreate(false)}
            />
          )}

          {!showCreate && (
            <>
              <div className="relative">
                <svg className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 5.196a7.5 7.5 0 0010.607 10.607z" />
                </svg>
                <input
                  type="text" value={search} onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search by name or MRN..."
                  className="w-full bg-white border border-gray-200 rounded-xl pl-10 pr-4 py-2.5 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:border-gray-300"
                />
              </div>

              {loading ? (
                <div className="flex items-center justify-center py-16 text-gray-400 text-sm">Loading...</div>
              ) : filtered.length === 0 ? (
                <div className="flex flex-col items-center justify-center py-16 text-center gap-3">
                  <div className="text-3xl">👤</div>
                  <p className="text-sm text-gray-500">{search ? 'No patients match your search.' : 'No patients yet.'}</p>
                  {!search && (
                    <button onClick={() => setShowCreate(true)} className="text-sm text-emerald-600 hover:text-emerald-700 font-medium">
                      Create your first patient →
                    </button>
                  )}
                </div>
              ) : (
                <div className="space-y-2">
                  {filtered.map((p) => (
                    <button
                      key={p.id}
                      onClick={() => navigate(`/patients/${p.id}`)}
                      className="w-full text-left bg-white border border-gray-200 hover:border-gray-300 hover:shadow-sm rounded-xl px-5 py-4 flex items-center gap-4 transition-all group"
                    >
                      <div className="w-10 h-10 rounded-full bg-gradient-to-br from-emerald-50 to-blue-50 border border-gray-200 flex items-center justify-center text-sm font-semibold text-emerald-700 shrink-0">
                        {p.name.charAt(0).toUpperCase()}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium text-gray-900 group-hover:text-emerald-600 transition-colors truncate">
                          {p.name}
                        </p>
                        <div className="flex items-center gap-3 mt-0.5">
                          {p.mrn && <span className="text-xs text-gray-400 font-mono">{p.mrn}</span>}
                          {p.dob && <span className="text-xs text-gray-400">{p.dob}</span>}
                        </div>
                      </div>
                      <div className="flex items-center gap-3 shrink-0">
                        {(p.variant_count ?? 0) > 0 && (
                          <span className="text-xs px-2 py-0.5 rounded-full bg-blue-50 text-blue-600 font-medium">
                            {p.variant_count} variant{p.variant_count !== 1 ? 's' : ''}
                          </span>
                        )}
                        {(p.medication_count ?? 0) > 0 && (
                          <span className="text-xs px-2 py-0.5 rounded-full bg-gray-100 text-gray-600 font-medium">
                            {p.medication_count} med{p.medication_count !== 1 ? 's' : ''}
                          </span>
                        )}
                        {(p.alert_count ?? 0) > 0 && (
                          <span className="text-xs px-2 py-0.5 rounded-full bg-red-50 text-red-600 font-medium">
                            {p.alert_count} alert{p.alert_count !== 1 ? 's' : ''}
                          </span>
                        )}
                        <svg className="w-4 h-4 text-gray-300 group-hover:text-gray-500 transition-colors" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                          <path strokeLinecap="round" strokeLinejoin="round" d="M8.25 4.5l7.5 7.5-7.5 7.5" />
                        </svg>
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
