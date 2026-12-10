import { useMutation, useQuery } from '@tanstack/react-query';
import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Alert, ScrollView, Text, View } from 'react-native';

import { ApiError } from '@/api/client';
import { getClinicalState, getDocumentImports, getHolds, getPatient, getTimeline, placeHold, releaseHold, uploadDocument } from '@/api/endpoints';
import { useAuth } from '@/auth/AuthProvider';
import { AlertBanner, Button, Card, EmptyState, ErrorState, LoadingState, StatusChip, TextField } from '@/design-system/components';
import { space, type, useTheme } from '@/design-system/tokens';
import { formatDateTime } from '@/domain/dates';
import { eventLabel } from '@/domain/events';
import { LANGUAGE_OPTIONS } from '@/domain/languages';
import { documentLabel } from '@/domain/imports';
import { can } from '@/domain/permissions';
import { pickDocument } from '@/services/pickDocument';

/** Doctors: read an outside report into a proposal, and see reports still waiting for review. */
function OutsideReports({ patientId }: { patientId: string }) {
  const t = useTheme();
  const pending = useQuery({ queryKey: ['document-imports', patientId], queryFn: () => getDocumentImports(patientId), gcTime: 0 });
  const upload = useMutation({
    mutationFn: async () => {
      const picked = await pickDocument();
      return picked ? uploadDocument(patientId, picked.data, picked.contentType) : null;
    },
    onSuccess: (imp) => {
      if (!imp) return;
      void pending.refetch();
      router.push({ pathname: '/imports/[id]', params: { id: imp.id } });
    },
    onError: (e) => Alert.alert('Could not read the report', e instanceof Error ? e.message : 'Check your connection and try again.'),
  });
  const waiting = (pending.data ?? []).filter((i) => i.status === 'PENDING_REVIEW');
  return (
    <Card title="Outside reports">
      <Text style={[type.small, { color: t.textMuted }]}>
        A laboratory or radiology report, prescription or vaccination record from elsewhere, as a PDF or photo. Software reads it; you check each entry before it is added. Needs the patient's consent to AI processing.
      </Text>
      {waiting.map((i) => (
        <Button
          key={i.id}
          size="sm"
          variant="secondary"
          title={`Review: ${[...new Set(i.segments.map((s) => documentLabel(s.document_type)))].join(', ') || 'report'}`}
          onPress={() => router.push({ pathname: '/imports/[id]', params: { id: i.id } })}
        />
      ))}
      <Button title={upload.isPending ? 'Reading the report…' : 'Import an outside report'} onPress={() => upload.mutate()} loading={upload.isPending} />
      {upload.error instanceof ApiError && upload.error.status === 409 ? (
        <Text style={[type.small, { color: t.warning }]}>{upload.error.message}</Text>
      ) : null}
    </Card>
  );
}

/** Admins only: stops retention jobs deleting anything about this patient while a legal matter is open. */
function LegalHold({ patientId }: { patientId: string }) {
  const t = useTheme();
  const holds = useQuery({ queryKey: ['legal-holds', patientId], queryFn: () => getHolds(patientId), gcTime: 0 });
  const [reason, setReason] = useState('');
  const refresh = () => { setReason(''); void holds.refetch(); };
  const fail = (e: unknown) => Alert.alert('Not saved', e instanceof Error ? e.message : 'Check your connection.');
  const place = useMutation({ mutationFn: () => placeHold(patientId, reason.trim()), onSuccess: refresh, onError: fail });
  const release = useMutation({ mutationFn: (id: string) => releaseHold(id, reason.trim()), onSuccess: refresh, onError: fail });
  const active = holds.data?.[0];
  return (
    <Card title="Legal hold">
      {active ? (
        <Text style={{ color: t.warning, fontWeight: '700' }}>On hold: {active.reason}. Deletion jobs will skip this patient, including audio whose time is up or whose consent was withdrawn.</Text>
      ) : (
        <Text style={{ color: t.textMuted }}>No hold. Place one when a complaint, claim or legal notice means records must be kept.</Text>
      )}
      <TextField label={active ? 'Why is the hold being released?' : 'Reason for the hold'} value={reason} onChangeText={setReason} />
      {active ? (
        <Button title="Release the hold" variant="secondary" disabled={reason.trim().length < 5} loading={release.isPending}
          onPress={() => Alert.alert('Release this hold?', 'Deletion jobs will treat this patient normally again.', [{ text: 'Keep it', style: 'cancel' }, { text: 'Release', onPress: () => release.mutate(active.id) }])} />
      ) : (
        <Button title="Place a legal hold" disabled={reason.trim().length < 5} loading={place.isPending} onPress={() => place.mutate()} />
      )}
    </Card>
  );
}

export function PatientProfileScreen() {
  const t = useTheme();
  const { me } = useAuth();
  const { id } = useLocalSearchParams<{ id: string }>();
  // Patient data is PHI: keep it in memory only while the screen is in use.
  const patient = useQuery({ queryKey: ['patient', id], queryFn: () => getPatient(id), gcTime: 0 });
  const showClinical = can(me, 'patient:clinical');
  const clinical = useQuery({ queryKey: ['clinical-state', id], queryFn: () => getClinicalState(id), enabled: showClinical, gcTime: 0 });
  const showTimeline = can(me, 'patient:timeline');
  const timeline = useQuery({
    queryKey: ['patient-timeline', id],
    queryFn: () => getTimeline(id),
    enabled: showTimeline,
    gcTime: 0,
  });

  if (patient.isPending) return <LoadingState label="Opening record…" />;
  if (patient.isError) return <ErrorState message="Could not open this patient." onRetry={() => patient.refetch()} />;
  const p = patient.data;

  return (
    <ScrollView contentContainerStyle={{ padding: space.md, gap: space.md }} automaticallyAdjustKeyboardInsets keyboardShouldPersistTaps="handled">
      {/* Patient header: identity is always the first thing on screen. */}
      <Card>
        <Text accessibilityRole="header" style={[type.display, { color: t.text }]}>{p.full_name}</Text>
        <Text style={{ color: t.textMuted }}>
          {p.mrn} · {p.age_years ?? '?'} yrs{p.dob_is_estimated ? ' (estimated)' : ''} · {p.administrative_gender}
        </Text>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
          <StatusChip label={`Speaks ${LANGUAGE_OPTIONS.find((l) => l.tag === p.preferred_language)?.label ?? p.preferred_language}`} />
          {p.identifiers.map((i) => (
            <StatusChip key={i.id} label={`${i.system.replace('_', ' ')} ${i.masked}${i.verified ? '' : ' (unverified)'}`} />
          ))}
        </View>
      </Card>

      {clinical.data?.alerts.map((a) => <AlertBanner key={a.code + a.message} level={a.level} message={a.message} />)}

      <Card title="Contact">
        <Text style={{ color: t.text }}>{p.mobile ?? 'No mobile number'}</Text>
        {p.address ? <Text style={{ color: t.textMuted }}>{p.address}</Text> : null}
        {p.emergency_contact_name ? (
          <Text style={{ color: t.textMuted }}>
            Emergency: {p.emergency_contact_name} {p.emergency_contact_phone ?? ''}
          </Text>
        ) : null}
      </Card>

      {can(me, 'appointment:manage') ? (
        <Button title="Book appointment" onPress={() => router.push({ pathname: '/appointments/book', params: { patientId: p.id, name: p.full_name } })} />
      ) : null}
      {can(me, 'consent:read') ? (
        <Button title="Consent" variant="secondary" onPress={() => router.push({ pathname: '/consent/[patientId]', params: { patientId: p.id } })} />
      ) : null}
      {can(me, 'queue:manage') ? (
        <Button title="Walk-in check-in" variant="secondary" onPress={() => router.push({ pathname: '/queue', params: { walkInPatientId: p.id, walkInName: p.full_name } })} />
      ) : null}

      {can(me, 'document:import') ? <OutsideReports patientId={id} /> : null}

      {can(me, 'legalhold:manage') ? <LegalHold patientId={id} /> : null}

      {showTimeline ? (
        <Card title="Timeline">
          {timeline.isPending ? (
            <LoadingState />
          ) : timeline.isError ? (
            <ErrorState message="Could not load the timeline." onRetry={() => timeline.refetch()} />
          ) : timeline.data.length === 0 ? (
            <EmptyState message="Nothing recorded yet." />
          ) : (
            timeline.data.map((e) => (
              <View key={e.id} style={{ flexDirection: 'row', justifyContent: 'space-between', paddingVertical: space.xs }}>
                <Text style={{ color: t.text }}>{eventLabel(e.event_type)}</Text>
                <Text style={{ color: t.textMuted }}>{formatDateTime(e.occurred_at)}</Text>
              </View>
            ))
          )}
        </Card>
      ) : null}
    </ScrollView>
  );
}
