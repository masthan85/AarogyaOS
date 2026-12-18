import { Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { useTheme } from '@/design-system/tokens';

/** True in builds made for the staging test server (EXPO_PUBLIC_TEST_SYSTEM=1). */
export const isTestSystem = (): boolean => process.env.EXPO_PUBLIC_TEST_SYSTEM === '1';

/**
 * A strip on every screen of a test build. A staging server has no data-processing agreements
 * behind it, so it must never receive a real patient's details, voice or reports. It sits at the
 * foot of the screen so it never competes with navigation headers for the status-bar space.
 */
export function TestSystemBanner() {
  const t = useTheme();
  const insets = useSafeAreaInsets();
  if (!isTestSystem()) return null;
  return (
    <View
      accessibilityRole="alert"
      style={{
        backgroundColor: t.warningSoft,
        borderTopColor: t.warning,
        borderTopWidth: 1,
        paddingTop: 6,
        paddingBottom: insets.bottom + 6,
        paddingHorizontal: 16,
      }}
    >
      <Text style={{ color: t.warning, fontWeight: '700', fontSize: 13, textAlign: 'center' }}>
        Test system: use invented patients only, never a real patient&apos;s details or voice.
      </Text>
    </View>
  );
}
