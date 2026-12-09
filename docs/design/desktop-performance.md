# Desktop UI and Lighthouse verification

The [HTML prototype](wellnexa-desktop.html) covers 28 public, patient, clinician, and local-admin screens with synthetic data. It runs offline and does not connect to the app. Its layout and color tokens were applied to the shared React workspace shell without replacing patient or clinician workflows.

## Desktop Lighthouse 13.0.1

These are one-run desktop lab measurements on the local optimized Next.js build with a warm, synthetic API. They are not live-user timings and do not include a Render cold start or time to complete sign-in. LCP measures when the largest visible content rendered.

| Screen | Performance | Accessibility | Best Practices | SEO | LCP |
|---|---:|---:|---:|---:|---:|
| Landing | 100 | 100 | 100 | 100 | 0.50 s |
| Sign in | 100 | 100 | 100 | 100 | 0.56 s |
| Create account | 100 | 100 | 100 | 100 | 0.56 s |

## Verified behavior

- Sign-in and registration render as initial HTML. Submission is disabled until session and deployment-mode checks succeed.
- A hosted session response that confirms normal production mode replaces a separate direct readiness request. Older backends and slow responses still have a mode-check fallback.
- The app no longer makes an expected failed guest request or fetches demo profiles in environments that do not have them.
- Non-care modules reduce the full summary poll from 30 seconds to two minutes while focused; care, medicine, reports, overview and reminders retain the 30-second check. Re-entering those views or restoring tab visibility still refreshes.
- A 980px coarse-pointer viewport shows the readable touch navigation rather than the desktop sidebar. The real 1366px desktop keeps its sidebar. The CSS loading indicator respects reduced motion.
- Browser tests checked registration, sign-out/sign-in, desktop/mobile layout, polling, Nexa citations, and cross-module reminders. Additional checks used a synthetic hosted response and axe on the authenticated dashboard.

Reproduce a desktop navigation audit on the locally running production build:

`lighthouse http://127.0.0.1:3000/workspace --preset=desktop --output=html`

See the [Next.js production checklist](https://nextjs.org/docs/app/guides/production-checklist) and [Chrome Lighthouse documentation](https://developer.chrome.com/docs/lighthouse/overview/).
