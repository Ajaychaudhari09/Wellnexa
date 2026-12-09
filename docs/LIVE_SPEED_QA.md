# WellNexa live speed check, December 9, 2026

Production revision tested: `0a1c64e2dfe1f24ff224783c23d0a9469c8ffa5c`.

| Live workspace check | Desktop | Mobile |
| --- | ---: | ---: |
| Lighthouse 13.7 performance | 99 | 95 |
| Accessibility / best practices / SEO | 100 / 100 / 100 | 100 / 100 / 100 |
| Largest Contentful Paint (Lighthouse simulated lab run) | 0.4 s | 1.1 s |
| Time to first HTML byte (median of 3 fresh Chromium contexts) | 6.21 s | 5.71 s |
| Sign-in button ready (median of the same 3 runs) | 7.13 s | 6.40 s |
| Authentication request duration (median of the same 3 runs) | 263 ms | 231 ms |

These were separate samples from one cloud test location, not field measurements
or a guarantee for a particular phone. The longest observed HTML wait was 14.0 s.
The signed-out desktop and mobile browser checks passed: form validation,
registration rendering, no horizontal overflow, and no page errors. Five HTTP
runs per endpoint checked the front page, workspace, registration, signed-out
startup, normal API status and database readiness. Signed-out health records
correctly returned HTTP 401. No production account or health data was used.

[Reminder's Vite shell](https://github.com/Ajaychaudhari09/reminder/blob/main/src/main.jsx)
renders independently of its
[session check](https://github.com/Ajaychaudhari09/reminder/blob/main/src/context/AuthContext.jsx).
WellNexa keeps the useful part: prerender the sign-in shell and make one
authoritative session check. It does not adopt sessionStorage tokens, the
database, or the hosting stack. A delayed session response that attests normal
mode no longer starts or waits for a redundant status check. Older or
unattested responses still take the mode-validation fallback. Profile settings
and the chat launcher load only after sign-in.

Matching local production builds reduced initial workspace JS from 659,585 to
648,693 bytes (gzip: 207,139 to 204,098; 11 scripts to 10). Chromium regression
tests validate fast and delayed verified startup and the legacy fail-closed
check. These are code-path/bundle improvements, not a measured reduction in
production time to first byte. The observed slow requests spent most of their
time waiting for the public HTML; the tests did not establish which part of the
CDN or network path caused that delay. A Render idle wake was not reproduced.
