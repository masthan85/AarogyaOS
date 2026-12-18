import { render, screen } from '@testing-library/react-native';

import { TestSystemBanner } from '../TestSystemBanner';

jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);

describe('test-system banner', () => {
  const original = process.env.EXPO_PUBLIC_TEST_SYSTEM;
  afterEach(() => {
    process.env.EXPO_PUBLIC_TEST_SYSTEM = original;
  });

  it('warns on every screen of a build made for the test server', async () => {
    process.env.EXPO_PUBLIC_TEST_SYSTEM = '1';
    await render(<TestSystemBanner />);
    expect(screen.getByText(/use invented patients only/)).toBeTruthy();
  });

  it('is absent from ordinary builds', async () => {
    delete process.env.EXPO_PUBLIC_TEST_SYSTEM;
    await render(<TestSystemBanner />);
    expect(screen.queryByText(/invented patients/)).toBeNull();
  });
});
