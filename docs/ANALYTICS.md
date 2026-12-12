# Privacy-friendly analytics

## Data model

`apps.analytics.AnalyticsEvent` stores a small event stream:

- `kind` — PWA prompt/installed/dismissed, search, lesson/course view, quiz complete;
- optional `user_uuid` for signed-in users;
- salted session hash for anonymous sessions;
- path and a tiny metadata object;
- timestamp.

It deliberately does **not** store IP addresses, user agents or raw search text.
Account deletion clears `user_uuid` from the user's analytics rows.

## Dashboards

`/control-panel/analytics/` shows:

- DAU / WAU / MAU from `DailyActivity`;
- learning funnel: enrollment → lesson started → lesson completed → quiz passed → certificate;
- course-level enrollment/completion;
- search totals, zero-result searches and PWA install conversion.

## Event sources

- PWA install button and `appinstalled` browser event post to
  `/api/analytics/pwa/`.
- Authenticated global searches are recorded with result count and query length
  only.
- Learning funnel values are computed from existing enrollment/progress/quiz/
  certificate tables, so no duplicate learning-event model is required.

## Privacy and retention

The event table is intentionally small and does not build advertising profiles.
A future retention command can delete events older than 180 days; currently the
table is cleaned as part of normal database maintenance and account deletion.
