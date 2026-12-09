import { Stack } from 'expo-router';
import { Text, useWindowDimensions, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { displayFont, layout, type, useTheme } from '@/design-system/tokens';
import { Sidebar } from '@/features/shell/Sidebar';
import { useAuth } from '@/auth/AuthProvider';
import { useServerReachable } from '@/services/connectivity';
import { useScreenGuard } from '@/services/screenGuard';

/**
 * Shown while the server cannot be reached. Nothing is saved offline, so the app says so plainly
 * instead of letting someone type into a form that will not go anywhere.
 */
function ConnectionBanner() {
  const t = useTheme();
  const insets = useSafeAreaInsets();
  if (useServerReachable()) return null;
  // The banner sits above the navigation header, so it must clear the status bar itself.
  return (
    <View accessibilityRole="alert" accessibilityLiveRegion="assertive" style={{ backgroundColor: t.warningSoft, borderBottomWidth: 1, borderBottomColor: t.warning, paddingTop: 10 + insets.top, paddingBottom: 10, paddingLeft: 16 + insets.left, paddingRight: 16 + insets.right }}>
      <Text style={{ color: t.warning, fontWeight: '700' }}>No connection to the clinic server</Text>
      <Text style={[type.small, { color: t.text }]}>Nothing you enter is saved until it returns. Each screen tells you when a save has gone through.</Text>
    </View>
  );
}

export default function AppLayout() {
  const t = useTheme();
  const { me } = useAuth();
  // Everything under this layout is signed-in content, much of it about patients.
  useScreenGuard(me?.protect_screens ?? true);
  const { width } = useWindowDimensions();
  // Wide screens (desktop browsers, landscape tablets) get a sidebar and a readable column;
  // phones keep the full-width stack and navigate from the home screen.
  const wide = width >= layout.wide;
  const stack = (
    <Stack
      screenOptions={{
        headerStyle: { backgroundColor: wide ? t.background : t.surface },
        headerTintColor: t.text,
        headerTitleStyle: { fontWeight: '700', fontFamily: displayFont, fontSize: wide ? 24 : 20 },
        headerShadowVisible: !wide,
        contentStyle: { backgroundColor: t.background },
      }}>
      {/* Home draws its own compact header: date, clinic and who is signed in. */}
      <Stack.Screen name="index" options={{ title: 'Home', headerShown: false }} />
      <Stack.Screen name="facilities" options={{ title: 'Facilities' }} />
      <Stack.Screen name="patients/index" options={{ title: 'Patients' }} />
      <Stack.Screen name="patients/new" options={{ title: 'New patient' }} />
      <Stack.Screen name="patients/[id]" options={{ title: 'Patient' }} />
      <Stack.Screen name="appointments/index" options={{ title: 'Appointments' }} />
      <Stack.Screen name="appointments/book" options={{ title: 'Book appointment' }} />
      <Stack.Screen name="results" options={{ title: 'Results to review' }} />
      <Stack.Screen name="billing/index" options={{ title: 'Billing' }} />
      <Stack.Screen name="billing/[id]" options={{ title: 'Invoice' }} />
      <Stack.Screen name="billing/prices" options={{ title: 'Price list' }} />
      <Stack.Screen name="billing/day" options={{ title: 'End of day' }} />
      <Stack.Screen name="pharmacy" options={{ title: 'Pharmacy' }} />
      <Stack.Screen name="cover" options={{ title: 'Cover while away' }} />
      <Stack.Screen name="follow-ups" options={{ title: 'Follow-ups' }} />
      <Stack.Screen name="lab" options={{ title: 'Orders and results' }} />
      <Stack.Screen name="queue" options={{ title: 'Queue' }} />
      <Stack.Screen name="triage/[appointmentId]" options={{ title: 'Triage' }} />
      <Stack.Screen name="consultation/[id]" options={{ title: 'Consultation' }} />
      <Stack.Screen name="consent/[patientId]" options={{ title: 'Consent' }} />
      <Stack.Screen name="imports/[id]" options={{ title: 'Outside report' }} />
      <Stack.Screen name="settings" options={{ title: 'Settings' }} />
      <Stack.Screen name="admin/index" options={{ title: 'Administration' }} />
      <Stack.Screen name="admin/policy" options={{ title: 'Organisation settings' }} />
      <Stack.Screen name="admin/staff" options={{ title: 'Staff and doctors' }} />
      <Stack.Screen name="admin/templates" options={{ title: 'Note layouts' }} />
      <Stack.Screen name="admin/knowledge" options={{ title: 'Reference library' }} />
      <Stack.Screen name="admin/activity" options={{ title: 'Usage and audit' }} />
    </Stack>
  );
  if (!wide) {
    return (
      <View style={{ flex: 1, backgroundColor: t.background }}>
        <ConnectionBanner />
        {stack}
      </View>
    );
  }
  return (
    <View style={{ flex: 1, flexDirection: 'row', backgroundColor: t.background }}>
      <Sidebar />
      <View style={{ flex: 1 }}>
        <ConnectionBanner />
        <View style={{ flex: 1, width: '100%', maxWidth: layout.content, alignSelf: 'center' }}>{stack}</View>
      </View>
    </View>
  );
}
