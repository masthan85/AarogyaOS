import type { DocumentImport, ImportItem, ImportSegment } from '@/api/schemas';

const DOCUMENT_LABELS: Record<string, string> = {
  LABORATORY_REPORT: 'Laboratory report',
  RADIOLOGY_REPORT: 'Radiology report',
  PRESCRIPTION: 'Prescription',
  IMMUNIZATION: 'Vaccination record',
  DISCHARGE_SUMMARY: 'Discharge summary',
  OP_CONSULTATION: 'Consultation note',
  HANDWRITTEN: 'Handwritten document',
  INVOICE: 'Bill or invoice',
  NON_MEDICAL: 'Not a medical document',
};

export const documentLabel = (type: string): string =>
  DOCUMENT_LABELS[type] ?? type.charAt(0) + type.slice(1).toLowerCase().replace(/_/g, ' ');

export function pagesLabel(seg: ImportSegment): string {
  const [from, to] = seg.pages;
  if (!from) return '';
  return to && to !== from ? `pages ${from}–${to}` : `page ${from}`;
}

/** The headline of a proposed entry, as printed on the report. */
export function itemTitle(item: ImportItem): string {
  switch (item.kind) {
    case 'LAB_RESULT':
      return item.test_name ?? 'Test';
    case 'RADIOLOGY_REPORT':
      return item.study ?? 'Imaging study';
    case 'MEDICATION':
      return item.name ?? 'Medicine';
    case 'IMMUNISATION':
      return item.vaccine ?? 'Vaccine';
  }
}

/** The values beneath the headline: exactly what was read, with nothing converted. */
export function itemDetail(item: ImportItem): string {
  const parts: (string | null | undefined)[] = [];
  if (item.kind === 'LAB_RESULT') {
    const value = item.value_numeric ?? item.value_text;
    parts.push(value ? [value, item.unit].filter(Boolean).join(' ') : null);
    const range = item.ref_text ?? (item.ref_low || item.ref_high ? `${item.ref_low ?? ''}–${item.ref_high ?? ''}` : null);
    parts.push(range ? `range ${range}` : null, item.observed_on ? `on ${item.observed_on}` : null);
  } else if (item.kind === 'RADIOLOGY_REPORT') {
    parts.push(item.conclusion, item.observed_on ? `on ${item.observed_on}` : null);
  } else if (item.kind === 'MEDICATION') {
    parts.push(item.dosage, item.route, item.instructions, item.prescribed_on ? `prescribed ${item.prescribed_on}` : null);
  } else {
    parts.push(item.given_on ? `given ${item.given_on}` : null, item.dose_number ? `dose ${item.dose_number}` : null, item.batch_number ? `batch ${item.batch_number}` : null);
  }
  if (item.code && item.code_system) parts.push(`${item.code_system} ${item.code}`);
  return parts.filter(Boolean).join(' · ');
}

export const whereItGoes: Record<ImportItem['kind'], string> = {
  LAB_RESULT: 'Results',
  RADIOLOGY_REPORT: 'Results',
  MEDICATION: 'Medicines',
  IMMUNISATION: 'Vaccinations',
};

/** Items ticked by default: those from parts that clearly name this patient. */
export function defaultSelection(imp: DocumentImport): Set<string> {
  return new Set(imp.items.filter((i) => imp.segments[i.segment]?.patient_match === 'MATCH').map((i) => i.id));
}

/** True when a ticked item comes from a part that does not clearly name this patient. */
export function needsIdentityConfirmation(imp: DocumentImport, selected: Set<string>): boolean {
  return imp.items.some((i) => selected.has(i.id) && imp.segments[i.segment]?.patient_match !== 'MATCH');
}

/** What to say about who the report names, or null when it clearly names this patient. */
export function identityWarning(seg: ImportSegment, chartName: string): string | null {
  if (seg.patient_match === 'MATCH') return null;
  const named = seg.patient?.name;
  if (seg.patient_match === 'MISMATCH') {
    const born = seg.patient?.birth_date ? `, born ${seg.patient.birth_date}` : '';
    return `This report names ${named ?? 'someone else'}${born}. This chart is ${chartName}. File it only if you are sure it is theirs.`;
  }
  return `This report does not name a patient. Check it belongs to ${chartName} before filing anything from it.`;
}
