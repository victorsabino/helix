import DOMPurify from 'dompurify';
import type { PatientProfile } from '../api/client';

/** Escape HTML entities to prevent XSS in report template strings */
function esc(str: string | number | boolean | null | undefined): string {
  return DOMPurify.sanitize(String(str ?? ''), { ALLOWED_TAGS: [], ALLOWED_ATTR: [] });
}

interface PatientReportProps {
  patient: PatientProfile;
}

export function PatientReport({ patient }: PatientReportProps) {
  const unresolved = patient.alerts.filter((a) => !a.resolved);
  const resolved = patient.alerts.filter((a) => a.resolved);

  return (
    <div
      style={{
        fontFamily: 'Georgia, serif',
        color: '#111',
        background: 'white',
        maxWidth: '800px',
        margin: '0 auto',
        padding: '40px',
        lineHeight: 1.6,
      }}
    >
      {/* Header */}
      <div style={{ borderBottom: '2px solid #333', paddingBottom: '16px', marginBottom: '24px' }}>
        <h1 style={{ margin: 0, fontSize: '24px', fontWeight: 700 }}>Pharmacogenomic Patient Summary</h1>
        <p style={{ margin: '4px 0 0', color: '#555', fontSize: '14px' }}>
          Generated: {new Date().toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' })}
        </p>
      </div>

      {/* Demographics */}
      <section style={{ marginBottom: '24px' }}>
        <h2 style={{ fontSize: '16px', fontWeight: 700, borderBottom: '1px solid #ccc', paddingBottom: '4px', marginBottom: '12px' }}>
          Patient Information
        </h2>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '14px' }}>
          <tbody>
            <tr>
              <td style={{ fontWeight: 600, width: '180px', paddingBottom: '6px' }}>Name</td>
              <td style={{ paddingBottom: '6px' }}>{patient.name}</td>
            </tr>
            {patient.mrn && (
              <tr>
                <td style={{ fontWeight: 600, paddingBottom: '6px' }}>MRN</td>
                <td style={{ paddingBottom: '6px' }}>{patient.mrn}</td>
              </tr>
            )}
            {patient.dob && (
              <tr>
                <td style={{ fontWeight: 600, paddingBottom: '6px' }}>Date of Birth</td>
                <td style={{ paddingBottom: '6px' }}>{patient.dob}</td>
              </tr>
            )}
            {patient.notes && (
              <tr>
                <td style={{ fontWeight: 600, paddingBottom: '6px' }}>Notes</td>
                <td style={{ paddingBottom: '6px' }}>{patient.notes}</td>
              </tr>
            )}
          </tbody>
        </table>
      </section>

      {/* Variants */}
      <section style={{ marginBottom: '24px' }}>
        <h2 style={{ fontSize: '16px', fontWeight: 700, borderBottom: '1px solid #ccc', paddingBottom: '4px', marginBottom: '12px' }}>
          Genetic Variants ({patient.variants.length})
        </h2>
        {patient.variants.length === 0 ? (
          <p style={{ color: '#666', fontSize: '14px', fontStyle: 'italic' }}>No variants recorded.</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '14px' }}>
            <thead>
              <tr style={{ backgroundColor: '#f5f5f5' }}>
                <th style={{ textAlign: 'left', padding: '6px 8px', border: '1px solid #ddd' }}>Gene</th>
                <th style={{ textAlign: 'left', padding: '6px 8px', border: '1px solid #ddd' }}>Variant</th>
                <th style={{ textAlign: 'left', padding: '6px 8px', border: '1px solid #ddd' }}>Phenotype</th>
                <th style={{ textAlign: 'left', padding: '6px 8px', border: '1px solid #ddd' }}>Status</th>
              </tr>
            </thead>
            <tbody>
              {patient.variants.map((v) => (
                <tr key={v.id}>
                  <td style={{ padding: '6px 8px', border: '1px solid #ddd', fontWeight: 600 }}>{v.gene}</td>
                  <td style={{ padding: '6px 8px', border: '1px solid #ddd', fontFamily: 'monospace' }}>{v.variant}</td>
                  <td style={{ padding: '6px 8px', border: '1px solid #ddd' }}>{v.phenotype || '—'}</td>
                  <td style={{ padding: '6px 8px', border: '1px solid #ddd' }}>{v.confirmed ? 'Confirmed' : 'Pending'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {/* Medications */}
      <section style={{ marginBottom: '24px' }}>
        <h2 style={{ fontSize: '16px', fontWeight: 700, borderBottom: '1px solid #ccc', paddingBottom: '4px', marginBottom: '12px' }}>
          Current Medications ({patient.medications.length})
        </h2>
        {patient.medications.length === 0 ? (
          <p style={{ color: '#666', fontSize: '14px', fontStyle: 'italic' }}>No medications recorded.</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '14px' }}>
            <thead>
              <tr style={{ backgroundColor: '#f5f5f5' }}>
                <th style={{ textAlign: 'left', padding: '6px 8px', border: '1px solid #ddd' }}>Drug</th>
                <th style={{ textAlign: 'left', padding: '6px 8px', border: '1px solid #ddd' }}>Dose</th>
                <th style={{ textAlign: 'left', padding: '6px 8px', border: '1px solid #ddd' }}>Frequency</th>
                <th style={{ textAlign: 'left', padding: '6px 8px', border: '1px solid #ddd' }}>Status</th>
              </tr>
            </thead>
            <tbody>
              {patient.medications.map((m) => (
                <tr key={m.id}>
                  <td style={{ padding: '6px 8px', border: '1px solid #ddd', textTransform: 'capitalize' }}>{m.drug_name}</td>
                  <td style={{ padding: '6px 8px', border: '1px solid #ddd' }}>{m.dose || '—'}</td>
                  <td style={{ padding: '6px 8px', border: '1px solid #ddd' }}>{m.frequency || '—'}</td>
                  <td style={{ padding: '6px 8px', border: '1px solid #ddd' }}>{m.status || 'Active'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {/* Active Alerts */}
      {unresolved.length > 0 && (
        <section style={{ marginBottom: '24px' }}>
          <h2 style={{ fontSize: '16px', fontWeight: 700, borderBottom: '1px solid #ccc', paddingBottom: '4px', marginBottom: '12px', color: '#b91c1c' }}>
            Active Drug Interaction Alerts ({unresolved.length})
          </h2>
          {unresolved.map((alert) => (
            <div
              key={alert.id}
              style={{
                border: `1px solid ${alert.severity === 'critical' ? '#fca5a5' : alert.severity === 'warning' ? '#fcd34d' : '#93c5fd'}`,
                borderLeft: `4px solid ${alert.severity === 'critical' ? '#dc2626' : alert.severity === 'warning' ? '#d97706' : '#3b82f6'}`,
                borderRadius: '4px',
                padding: '12px',
                marginBottom: '10px',
                backgroundColor: '#fafafa',
              }}
            >
              <div style={{ fontWeight: 700, marginBottom: '4px', fontSize: '14px' }}>
                {alert.severity.toUpperCase()} — {alert.gene && alert.drug ? `${alert.gene} / ${alert.drug}` : alert.gene || alert.drug || 'Drug Interaction'}
                {alert.cpic_level && <span style={{ marginLeft: '8px', fontWeight: 400, color: '#555', fontSize: '12px' }}>CPIC Level {alert.cpic_level}</span>}
              </div>
              <div style={{ fontSize: '14px', color: '#333', marginBottom: '4px' }}>{alert.message}</div>
              {alert.recommendation && (
                <div style={{ fontSize: '13px', color: '#555', fontStyle: 'italic' }}>
                  Recommendation: {alert.recommendation}
                </div>
              )}
            </div>
          ))}
        </section>
      )}

      {/* Resolved Alerts */}
      {resolved.length > 0 && (
        <section style={{ marginBottom: '24px' }}>
          <h2 style={{ fontSize: '16px', fontWeight: 700, borderBottom: '1px solid #ccc', paddingBottom: '4px', marginBottom: '12px', color: '#555' }}>
            Resolved Alerts ({resolved.length})
          </h2>
          {resolved.map((alert) => (
            <div key={alert.id} style={{ fontSize: '14px', color: '#777', marginBottom: '6px', paddingLeft: '8px', borderLeft: '2px solid #ccc' }}>
              {alert.gene && alert.drug ? `${alert.gene} / ${alert.drug}: ` : ''}{alert.message}
            </div>
          ))}
        </section>
      )}

      {/* Footer */}
      <div style={{ borderTop: '1px solid #ccc', paddingTop: '12px', marginTop: '32px', fontSize: '11px', color: '#888' }}>
        <p style={{ margin: 0 }}>
          This report is generated based on CPIC (Clinical Pharmacogenomics Implementation Consortium) guidelines.
          All pharmacogenomic recommendations should be reviewed by a qualified healthcare professional before clinical implementation.
        </p>
      </div>
    </div>
  );
}

export function openPatientReportWindow(patient: PatientProfile) {
  const win = window.open('', '_blank', 'width=900,height=700');
  if (!win) return;

  win.document.write(`<!DOCTYPE html><html><head>
    <title>Patient Summary — ${patient.name}</title>
    <meta charset="utf-8" />
    <style>
      body { margin: 0; padding: 0; background: white; }
      @media print { body { margin: 0; } }
    </style>
  </head><body><div id="root"></div></body></html>`);
  win.document.close();

  // Serialize to static HTML via a temporary div
  const container = win.document.getElementById('root')!;
  const lines: string[] = [];

  function renderReport() {
    const p = patient;
    const unresolved = p.alerts.filter((a) => !a.resolved);
    const resolved = p.alerts.filter((a) => a.resolved);

    lines.push(`<div style="font-family:Georgia,serif;color:#111;background:white;max-width:800px;margin:0 auto;padding:40px;line-height:1.6">`);
    lines.push(`<div style="border-bottom:2px solid #333;padding-bottom:16px;margin-bottom:24px"><h1 style="margin:0;font-size:24px;font-weight:700">Pharmacogenomic Patient Summary</h1><p style="margin:4px 0 0;color:#555;font-size:14px">Generated: ${new Date().toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' })}</p></div>`);

    // Demographics
    lines.push(`<section style="margin-bottom:24px"><h2 style="font-size:16px;font-weight:700;border-bottom:1px solid #ccc;padding-bottom:4px;margin-bottom:12px">Patient Information</h2><table style="width:100%;border-collapse:collapse;font-size:14px"><tbody>`);
    lines.push(`<tr><td style="font-weight:600;width:180px;padding-bottom:6px">Name</td><td style="padding-bottom:6px">${p.name}</td></tr>`);
    if (p.mrn) lines.push(`<tr><td style="font-weight:600;padding-bottom:6px">MRN</td><td style="padding-bottom:6px">${p.mrn}</td></tr>`);
    if (p.dob) lines.push(`<tr><td style="font-weight:600;padding-bottom:6px">Date of Birth</td><td style="padding-bottom:6px">${p.dob}</td></tr>`);
    if (p.notes) lines.push(`<tr><td style="font-weight:600;padding-bottom:6px">Notes</td><td style="padding-bottom:6px">${p.notes}</td></tr>`);
    lines.push(`</tbody></table></section>`);

    // Variants
    lines.push(`<section style="margin-bottom:24px"><h2 style="font-size:16px;font-weight:700;border-bottom:1px solid #ccc;padding-bottom:4px;margin-bottom:12px">Genetic Variants (${p.variants.length})</h2>`);
    if (p.variants.length === 0) {
      lines.push(`<p style="color:#666;font-size:14px;font-style:italic">No variants recorded.</p>`);
    } else {
      lines.push(`<table style="width:100%;border-collapse:collapse;font-size:14px"><thead><tr style="background-color:#f5f5f5"><th style="text-align:left;padding:6px 8px;border:1px solid #ddd">Gene</th><th style="text-align:left;padding:6px 8px;border:1px solid #ddd">Variant</th><th style="text-align:left;padding:6px 8px;border:1px solid #ddd">Phenotype</th><th style="text-align:left;padding:6px 8px;border:1px solid #ddd">Status</th></tr></thead><tbody>`);
      for (const v of p.variants) {
        lines.push(`<tr><td style="padding:6px 8px;border:1px solid #ddd;font-weight:600">${esc(v.gene)}</td><td style="padding:6px 8px;border:1px solid #ddd;font-family:monospace">${esc(v.variant)}</td><td style="padding:6px 8px;border:1px solid #ddd">${esc(v.phenotype || '—')}</td><td style="padding:6px 8px;border:1px solid #ddd">${v.confirmed ? 'Confirmed' : 'Pending'}</td></tr>`);
      }
      lines.push(`</tbody></table>`);
    }
    lines.push(`</section>`);

    // Medications
    lines.push(`<section style="margin-bottom:24px"><h2 style="font-size:16px;font-weight:700;border-bottom:1px solid #ccc;padding-bottom:4px;margin-bottom:12px">Current Medications (${p.medications.length})</h2>`);
    if (p.medications.length === 0) {
      lines.push(`<p style="color:#666;font-size:14px;font-style:italic">No medications recorded.</p>`);
    } else {
      lines.push(`<table style="width:100%;border-collapse:collapse;font-size:14px"><thead><tr style="background-color:#f5f5f5"><th style="text-align:left;padding:6px 8px;border:1px solid #ddd">Drug</th><th style="text-align:left;padding:6px 8px;border:1px solid #ddd">Dose</th><th style="text-align:left;padding:6px 8px;border:1px solid #ddd">Frequency</th><th style="text-align:left;padding:6px 8px;border:1px solid #ddd">Status</th></tr></thead><tbody>`);
      for (const m of p.medications) {
        lines.push(`<tr><td style="padding:6px 8px;border:1px solid #ddd;text-transform:capitalize">${esc(m.drug_name)}</td><td style="padding:6px 8px;border:1px solid #ddd">${esc(m.dose || '—')}</td><td style="padding:6px 8px;border:1px solid #ddd">${esc(m.frequency || '—')}</td><td style="padding:6px 8px;border:1px solid #ddd">${esc(m.status || 'Active')}</td></tr>`);
      }
      lines.push(`</tbody></table>`);
    }
    lines.push(`</section>`);

    // Active alerts
    if (unresolved.length > 0) {
      lines.push(`<section style="margin-bottom:24px"><h2 style="font-size:16px;font-weight:700;border-bottom:1px solid #ccc;padding-bottom:4px;margin-bottom:12px;color:#b91c1c">Active Drug Interaction Alerts (${unresolved.length})</h2>`);
      for (const alert of unresolved) {
        const color = alert.severity === 'critical' ? '#dc2626' : alert.severity === 'warning' ? '#d97706' : '#3b82f6';
        const bgColor = alert.severity === 'critical' ? '#fca5a5' : alert.severity === 'warning' ? '#fcd34d' : '#93c5fd';
        lines.push(`<div style="border:1px solid ${bgColor};border-left:4px solid ${color};border-radius:4px;padding:12px;margin-bottom:10px;background-color:#fafafa">`);
        lines.push(`<div style="font-weight:700;margin-bottom:4px;font-size:14px">${alert.severity.toUpperCase()} — ${alert.gene && alert.drug ? `${alert.gene} / ${alert.drug}` : alert.gene || alert.drug || 'Drug Interaction'}${alert.cpic_level ? ` <span style="margin-left:8px;font-weight:400;color:#555;font-size:12px">CPIC Level ${alert.cpic_level}</span>` : ''}</div>`);
        lines.push(`<div style="font-size:14px;color:#333;margin-bottom:4px">${alert.message}</div>`);
        if (alert.recommendation) lines.push(`<div style="font-size:13px;color:#555;font-style:italic">Recommendation: ${alert.recommendation}</div>`);
        lines.push(`</div>`);
      }
      lines.push(`</section>`);
    }

    // Resolved
    if (resolved.length > 0) {
      lines.push(`<section style="margin-bottom:24px"><h2 style="font-size:16px;font-weight:700;border-bottom:1px solid #ccc;padding-bottom:4px;margin-bottom:12px;color:#555">Resolved Alerts (${resolved.length})</h2>`);
      for (const alert of resolved) {
        lines.push(`<div style="font-size:14px;color:#777;margin-bottom:6px;padding-left:8px;border-left:2px solid #ccc">${alert.gene && alert.drug ? `${alert.gene} / ${alert.drug}: ` : ''}${alert.message}</div>`);
      }
      lines.push(`</section>`);
    }

    // Footer
    lines.push(`<div style="border-top:1px solid #ccc;padding-top:12px;margin-top:32px;font-size:11px;color:#888"><p style="margin:0">This report is generated based on CPIC (Clinical Pharmacogenomics Implementation Consortium) guidelines. All pharmacogenomic recommendations should be reviewed by a qualified healthcare professional before clinical implementation.</p></div>`);
    lines.push(`</div>`);
  }

  renderReport();
  container.innerHTML = lines.join('');

  setTimeout(() => win.print(), 300);
}
