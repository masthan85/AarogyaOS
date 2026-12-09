import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Alert, Pressable, ScrollView, Text, View } from 'react-native';

import { ApiError } from '@/api/client';
import { discardDocumentImport, getDocumentImport, getPatient, reviewDocumentImport } from '@/api/endpoints';
import type { DocumentImport, ImportItem } from '@/api/schemas';
import { AlertBanner, Button, Card, ErrorState, Lead, LoadingState, StatusChip } from '@/design-system/components';
import { Icon } from '@/design-system/icons';
import { MIN_TOUCH, radius, space, type, useTheme } from '@/design-system/tokens';
import {
  defaultSelection,
  documentLabel,
  identityWarning,
  itemDetail,
  itemTitle,
  needsIdentityConfirmation,
  pagesLabel,
  whereItGoes,
} from '@/domain/imports';

function Tick({ checked, label, detail, onPress, disabled }: { checked: boolean; label: string; detail?: string; onPress: () => void; disabled?: boolean }) {
  const t = useTheme();
  return (
    <Pressable
      accessibilityRole="checkbox"
      aria-checked={checked}
      accessibilityLabel={detail ? `${label}. ${detail}` : label}
      onPress={onPress}
      disabled={disabled}
      style={({ pressed }) => ({ flexDirection: 'row', alignItems: 'flex-start', gap: space.sm, minHeight: MIN_TOUCH, paddingVertical: space.xs, opacity: pressed ? 0.7 : 1 })}>
      <View style={{ paddingTop: 2 }}>
        <Icon name={checked ? 'check-square' : 'square'} size={22} color={checked ? t.primary : t.textMuted} />
      </View>
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={[type.body, { color: t.text, fontWeight: '600' }]}>{label}</Text>
        {detail ? <Text style={[type.small, { color: t.textMuted }]}>{detail}</Text> : null}
      </View>
    </Pressable>
  );
}

/** A decided item: one quiet line saying where it went. */
function Decided({ item }: { item: ImportItem }) {
  const t = useTheme();
  const added = item.decision === 'ACCEPTED';
  return (
    <View style={{ flexDirection: 'row', gap: space.sm, paddingVertical: space.xs, alignItems: 'flex-start' }}>
      <View style={{ paddingTop: 3 }}>
        <Icon name={added ? 'check' : 'x'} size={16} color={added ? t.success : t.textMuted} />
      </View>
      <View style={{ flex: 1 }}>
        <Text style={[type.body, { color: added ? t.text : t.textMuted }]}>{itemTitle(item)}</Text>
        <Text style={[type.small, { color: t.textMuted }]}>{added ? `Added to ${whereItGoes[item.kind]}` : 'Left out'} · {itemDetail(item)}</Text>
      </View>
    </View>
  );
}

function Review({ imp, chartName }: { imp: DocumentImport; chartName: string }) {
  const t = useTheme();
  const qc = useQueryClient();
  const [selected, setSelected] = useState(() => defaultSelection(imp));
  const [confirmed, setConfirmed] = useState(false);
  const unsure = needsIdentityConfirmation(imp, selected);
  const done = (next: DocumentImport) => {
    qc.setQueryData(['document-import', imp.id], next);
    void qc.invalidateQueries({ queryKey: ['clinical-state', imp.patient_id] });
    void qc.invalidateQueries({ queryKey: ['document-imports', imp.patient_id] });
  };
  const fail = (e: unknown) => Alert.alert('Not filed', e instanceof ApiError ? e.message : 'Check your connection and try again.');
  const file = useMutation({ mutationFn: () => reviewDocumentImport(imp.id, [...selected], unsure && confirmed), onSuccess: done, onError: fail });
  const discard = useMutation({ mutationFn: () => discardDocumentImport(imp.id), onSuccess: done, onError: fail });
  const toggle = (id: string) =>
    setSelected((s) => {
      const next = new Set(s);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const count = selected.size;

  return (
    <>
      <Lead>
        Read by software from the uploaded file, which was not kept. Check each entry against the report itself: only the ones you tick are added to {chartName}'s chart, marked as from an outside report.
      </Lead>
      {imp.segments.map((seg, s) => {
        const items = imp.items.filter((i) => i.segment === s);
        const warning = identityWarning(seg, chartName);
        return (
          <Card key={s} title={[documentLabel(seg.document_type), pagesLabel(seg)].filter(Boolean).join(', ')}>
            {warning ? <AlertBanner level="WARNING" message={warning} /> : null}
            {seg.note ? <Text style={[type.small, { color: t.textMuted }]}>{seg.note}</Text> : null}
            {items.map((i) => (
              <Tick key={i.id} checked={selected.has(i.id)} label={itemTitle(i)} detail={itemDetail(i)} onPress={() => toggle(i.id)} />
            ))}
            {seg.skipped ? (
              <Text style={[type.small, { color: t.warning }]}>
                {seg.skipped === 1 ? 'One entry' : `${seg.skipped} entries`} could not be read completely and {seg.skipped === 1 ? 'is' : 'are'} not shown. Record from the report by hand if needed.
              </Text>
            ) : null}
          </Card>
        );
      })}
      {unsure ? (
        <View style={{ borderRadius: radius.md, borderWidth: 1, borderColor: t.warning, padding: space.sm }}>
          <Tick checked={confirmed} label={`I have checked that this report belongs to ${chartName}`} onPress={() => setConfirmed((c) => !c)} />
        </View>
      ) : null}
      <Button
        title={count ? `Add ${count} ${count === 1 ? 'entry' : 'entries'} to the chart` : 'Tick the entries to add'}
        onPress={() => file.mutate()}
        loading={file.isPending}
        disabled={!count || (unsure && !confirmed) || discard.isPending}
      />
      <Button title="Discard this report" variant="ghost" onPress={() => discard.mutate()} loading={discard.isPending} disabled={file.isPending} />
    </>
  );
}

export function ImportReviewScreen() {
  const t = useTheme();
  const { id } = useLocalSearchParams<{ id: string }>();
  const q = useQuery({ queryKey: ['document-import', id], queryFn: () => getDocumentImport(id), gcTime: 0 });
  const patient = useQuery({ queryKey: ['patient', q.data?.patient_id], queryFn: () => getPatient(q.data!.patient_id), enabled: !!q.data, gcTime: 0 });
  if (q.isPending) return <LoadingState label="Opening the report…" />;
  if (q.isError) return <ErrorState message="Could not open this report." onRetry={() => q.refetch()} />;
  const imp = q.data;
  const chartName = patient.data?.full_name ?? 'this patient';
  return (
    <ScrollView contentContainerStyle={{ padding: space.md, gap: space.md, width: '100%', maxWidth: 720 }} automaticallyAdjustKeyboardInsets>
      <Text accessibilityRole="header" style={[type.title, { color: t.text }]}>{chartName}</Text>
      {imp.status === 'PENDING_REVIEW' ? (
        <Review imp={imp} chartName={chartName} />
      ) : (
        <>
          <StatusChip label={imp.status === 'ACCEPTED' ? 'Filed' : 'Discarded'} tone={imp.status === 'ACCEPTED' ? 'success' : 'neutral'} />
          <Card>{imp.items.length ? imp.items.map((i) => <Decided key={i.id} item={i} />) : <Text style={{ color: t.textMuted }}>Nothing was read from this report.</Text>}</Card>
          <Button title="Back to the patient" variant="secondary" onPress={() => router.back()} />
        </>
      )}
    </ScrollView>
  );
}
