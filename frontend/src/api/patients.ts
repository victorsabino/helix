// Re-export patient API functions from client with string ID wrappers
// (The backend uses numeric IDs internally; we accept strings from URL params)

export {
  listPatients,
  createPatient,
  addVariant,
  confirmVariant,
  addMedication,
  updateMedication,
  uploadDocument,
  parseDocument,
  checkInteractions,
} from './client';

export type {
  Patient,
  Variant,
  Medication,
  Alert,
  Document,
  PatientProfile,
} from './client';

import {
  getPatient as _getPatient,
  listDocuments as _listDocuments,
} from './client';
import type { PatientProfile, Document } from './client';

const API_BASE = '/api';

export async function getPatient(id: string): Promise<PatientProfile> {
  return _getPatient(Number(id));
}

export async function listDocuments(patientId: string): Promise<Document[]> {
  return _listDocuments(Number(patientId));
}

export function getDocumentDownloadUrl(patientId: string, docId: string): string {
  return `${API_BASE}/patients/${patientId}/documents/${docId}/download`;
}

export async function resolveAlert(patientId: string, alertId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/patients/${patientId}/alerts/${alertId}/resolve`, {
    method: 'PUT',
  });
  if (!res.ok) throw new Error(`Failed to resolve alert: ${res.statusText}`);
}
