import type { DocumentImport, ImportItem } from '@/api/schemas';

import { defaultSelection, documentLabel, identityWarning, itemDetail, itemTitle, needsIdentityConfirmation } from '../imports';

const lab: ImportItem = {
  id: 'a', kind: 'LAB_RESULT', segment: 0, test_name: 'HbA1c', value_numeric: '7.2', unit: '%',
  ref_text: '4.0-5.6', observed_on: '2026-11-02', code: '4548-4', code_system: 'LOINC',
};
const med: ImportItem = { id: 'b', kind: 'MEDICATION', segment: 1, name: 'Metformin 500 mg', dosage: '1 tablet twice daily', route: 'Oral' };

const imp = (matches: ('MATCH' | 'MISMATCH' | 'UNKNOWN')[]): DocumentImport => ({
  id: 'i', patient_id: 'p', status: 'PENDING_REVIEW', provider: 'x', mime_type: 'application/pdf', size_bytes: 1,
  created_at: '', reviewed_at: null, items: [lab, med],
  segments: matches.map((m) => ({ document_type: 'LABORATORY_REPORT', pages: [1, 1], patient_match: m, skipped: 0, patient: { name: 'Ravi Teja' } })),
});

describe('outside reports', () => {
  it('shows exactly what was read, with the code', () => {
    expect(itemTitle(lab)).toBe('HbA1c');
    expect(itemDetail(lab)).toBe('7.2 % · range 4.0-5.6 · on 2026-11-02 · LOINC 4548-4');
    expect(itemDetail(med)).toBe('1 tablet twice daily · Oral');
    expect(documentLabel('IMMUNIZATION')).toBe('Vaccination record');
    expect(documentLabel('SMART_REPORT')).toBe('Smart report');
  });

  it('ticks only entries from parts that clearly name this patient', () => {
    expect([...defaultSelection(imp(['MATCH', 'MISMATCH']))]).toEqual(['a']);
    expect(needsIdentityConfirmation(imp(['MATCH', 'MISMATCH']), new Set(['a']))).toBe(false);
    expect(needsIdentityConfirmation(imp(['MATCH', 'MISMATCH']), new Set(['a', 'b']))).toBe(true);
    expect(needsIdentityConfirmation(imp(['MATCH', 'UNKNOWN']), new Set(['b']))).toBe(true);
  });

  it('names both people when the report does not match the chart', () => {
    const [, seg] = imp(['MATCH', 'MISMATCH']).segments;
    expect(identityWarning(seg, 'Lakshmi Devi')).toContain('names Ravi Teja. This chart is Lakshmi Devi');
    expect(identityWarning({ ...seg, patient_match: 'MATCH' }, 'Lakshmi Devi')).toBeNull();
    expect(identityWarning({ ...seg, patient_match: 'UNKNOWN', patient: null }, 'Lakshmi Devi')).toContain('does not name a patient');
  });
});
