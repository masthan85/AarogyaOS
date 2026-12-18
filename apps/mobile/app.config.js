// Adds build-time checks and options to app.json (which stays the main configuration).
//  - Builds for the staging test server (EXPO_PUBLIC_TEST_SYSTEM=1) must point at an https:// API
//    that is not a placeholder, so a test build never ships pointing at the wrong place.
//  - EXPO_WEB_OUTPUT=single exports the web app as a single page, for Cloudflare Pages
//    (scripts/build-pages.sh). The default stays app.json's static export, used by the browser tests.
module.exports = ({ config }) => {
  if (process.env.EXPO_PUBLIC_TEST_SYSTEM === '1') {
    const api = process.env.EXPO_PUBLIC_API_URL ?? '';
    if (!api.startsWith('https://') || /example|your-domain/.test(api)) {
      throw new Error(
        `EXPO_PUBLIC_API_URL must be the staging API's https:// address (got "${api}"). ` +
          'Set it in eas.json or the build environment; see docs/STAGING-CLOUDFLARE.md.',
      );
    }
  }
  const output = process.env.EXPO_WEB_OUTPUT === 'single' ? 'single' : config.web?.output;
  return { ...config, web: { ...config.web, output } };
};
