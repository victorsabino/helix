import { useState, useRef } from 'react';
import type { DragEvent, ChangeEvent } from 'react';
import type { Variant } from '../../api/client';

interface Props {
  patientId: string;
  onUpload: (file: File) => Promise<{ id: number; filename: string; original_name: string }>;
  onParse: (docId: string) => Promise<{ proposed_variants: Variant[] }>;
  onConfirmVariant: (variantId: string) => Promise<void>;
  onAddVariant: (data: { gene: string; variant: string; phenotype?: string }) => Promise<void>;
}

interface UploadedDoc {
  id: number;
  filename: string;
  original_name: string;
}

interface ProposedVariant extends Variant {
  _status?: 'confirmed' | 'rejected';
}

export function DocumentUpload({ onUpload, onParse, onConfirmVariant, onAddVariant }: Props) {
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [parsing, setParsing] = useState(false);
  const [uploadedDoc, setUploadedDoc] = useState<UploadedDoc | null>(null);
  const [proposed, setProposed] = useState<ProposedVariant[]>([]);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  async function handleFile(file: File) {
    setUploading(true);
    setError(null);
    try {
      const doc = await onUpload(file);
      setUploadedDoc(doc);
      setProposed([]);
    } catch (e) {
      setError(String(e));
    } finally {
      setUploading(false);
    }
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files[0];
    if (file) handleFile(file);
  }

  function onFileChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) handleFile(file);
  }

  async function handleParse() {
    if (!uploadedDoc) return;
    setParsing(true);
    setError(null);
    try {
      const result = await onParse(String(uploadedDoc.id));
      setProposed(result.proposed_variants.map((v) => ({ ...v, _status: undefined })));
    } catch (e) {
      setError(String(e));
    } finally {
      setParsing(false);
    }
  }

  async function handleConfirm(idx: number, variant: ProposedVariant) {
    try {
      if (variant.id) {
        await onConfirmVariant(String(variant.id));
      } else {
        await onAddVariant({ gene: variant.gene, variant: variant.variant, phenotype: variant.phenotype });
      }
      setProposed((prev) =>
        prev.map((v, i) => (i === idx ? { ...v, _status: 'confirmed' } : v))
      );
    } catch (e) {
      setError(String(e));
    }
  }

  function handleReject(idx: number) {
    setProposed((prev) =>
      prev.map((v, i) => (i === idx ? { ...v, _status: 'rejected' } : v))
    );
  }

  return (
    <div className="space-y-4">
      {/* Dropzone */}
      {!uploadedDoc && (
        <div
          onClick={() => inputRef.current?.click()}
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className={`border-2 border-dashed rounded-xl p-10 text-center cursor-pointer transition-colors ${
            dragging
              ? 'border-emerald-500 bg-emerald-950/30'
              : 'border-gray-700 hover:border-gray-600 hover:bg-gray-800/30'
          }`}
        >
          <input
            ref={inputRef}
            type="file"
            className="hidden"
            accept=".pdf,.txt,.docx,.png,.jpg"
            onChange={onFileChange}
          />
          {uploading ? (
            <div className="flex flex-col items-center gap-2">
              <div className="w-6 h-6 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />
              <p className="text-sm text-gray-400">Uploading...</p>
            </div>
          ) : (
            <div className="flex flex-col items-center gap-3">
              <svg className="w-8 h-8 text-gray-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
              </svg>
              <div>
                <p className="text-sm text-gray-300 font-medium">Drop a file here or click to upload</p>
                <p className="text-xs text-gray-600 mt-1">PDF, TXT, DOCX, PNG, JPG</p>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Uploaded file info */}
      {uploadedDoc && (
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4 flex items-center gap-3">
          <svg className="w-5 h-5 text-emerald-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m2.25 0H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z" />
          </svg>
          <div className="flex-1 min-w-0">
            <p className="text-sm text-white truncate">{uploadedDoc.original_name}</p>
            <p className="text-xs text-gray-500">Uploaded successfully</p>
          </div>
          <button
            onClick={handleParse}
            disabled={parsing}
            className="shrink-0 flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-emerald-700 hover:bg-emerald-600 disabled:opacity-50 text-white rounded-lg transition-colors"
          >
            {parsing ? (
              <>
                <div className="w-3 h-3 border border-white border-t-transparent rounded-full animate-spin" />
                Extracting...
              </>
            ) : (
              <>
                <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M9.75 3.104v5.714a2.25 2.25 0 01-.659 1.591L5 14.5M9.75 3.104c-.251.023-.501.05-.75.082m.75-.082a24.301 24.301 0 014.5 0m0 0v5.714c0 .597.237 1.17.659 1.591L19.8 15m-6.75-8.75a24.301 24.301 0 014.5 0" />
                </svg>
                Extract Variants with AI
              </>
            )}
          </button>
          <button
            onClick={() => { setUploadedDoc(null); setProposed([]); }}
            className="shrink-0 p-1 text-gray-600 hover:text-gray-300 transition-colors"
          >
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
      )}

      {/* Error */}
      {error && (
        <p className="text-xs text-red-400 px-1">{error}</p>
      )}

      {/* Proposed variants */}
      {proposed.length > 0 && (
        <div className="space-y-2">
          <p className="text-xs font-medium text-gray-500 uppercase tracking-wider px-1">
            Proposed variants — confirm or reject each
          </p>
          {proposed.map((v, idx) => (
            <div
              key={idx}
              className={`flex items-center gap-3 bg-gray-900 border rounded-xl px-4 py-3 transition-opacity ${
                v._status === 'rejected' ? 'opacity-40 border-gray-800' : 'border-gray-800'
              } ${v._status === 'confirmed' ? 'border-emerald-900/60' : ''}`}
            >
              <div className="flex-1 min-w-0">
                <span className="text-sm font-mono font-semibold text-white">{v.gene}</span>
                <span className="text-gray-600 mx-1.5 text-xs">·</span>
                <span className="text-sm font-mono text-gray-300">{v.variant}</span>
                {v.phenotype && (
                  <span className="ml-2 text-xs text-gray-500">{v.phenotype}</span>
                )}
              </div>
              {v._status === 'confirmed' ? (
                <span className="text-xs text-emerald-400 font-medium">Confirmed</span>
              ) : v._status === 'rejected' ? (
                <span className="text-xs text-gray-600 font-medium">Rejected</span>
              ) : (
                <div className="flex gap-2 shrink-0">
                  <button
                    onClick={() => handleConfirm(idx, v)}
                    className="px-3 py-1 text-xs font-medium bg-emerald-900/60 hover:bg-emerald-800 text-emerald-300 rounded-lg transition-colors"
                  >
                    Confirm
                  </button>
                  <button
                    onClick={() => handleReject(idx)}
                    className="px-3 py-1 text-xs font-medium bg-gray-800 hover:bg-gray-700 text-gray-400 rounded-lg transition-colors"
                  >
                    Reject
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
