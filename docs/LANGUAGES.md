# Languages

Virus-Coding supports **three UI languages**:

| Code | Native name | Direction | Default |
|---|---|---|---|
| `uz` | O‘zbekcha | LTR | Yes |
| `en` | English | LTR | No |
| `ru` | Русский | LTR | No |

## How selection works

1. With no language cookie, the UI opens in **Uzbek**.
2. The browser `Accept-Language` is detected; if it matches English or Russian, a suggestion banner is shown. The default never changes without a click.
3. Header, mobile drawer and Settings → Preferences all POST to `/i18n/switch/`.
4. The choice is stored in the `virus_language` cookie for one year and in `User.language` for signed-in users.
5. A signed-in user's saved language applies on a new device when no cookie exists.

## Catalog coverage

- `locale/en` and `locale/ru` contain the UI catalogs; Uzbek is the source language.
- Navigation, authentication, dashboard, courses, lessons, quizzes, coding editor, games, leaderboard, Q&A, chat, notifications, certificates, legal/help pages, control panel, error pages and the 503 maintenance page are covered.
- Dynamic course/lesson content is authored in the course's source language (`uz`, `en` or `ru`) and translated per language through `/control-panel/translations/`; the admin Tarjima section has Uzbek, Russian and English tabs listing every course, marks missing/partial translations, and falls back to the source language when a translation is missing. Seeded FAQ/marketing copy remains in its authored language until translated.
- The UI catalogs are machine-assisted; a native-speaker review is recommended before public launch.

## Editing translations

```powershell
# Edit locale/en/LC_MESSAGES/django.po or locale/ru/LC_MESSAGES/django.po
python scripts\build_locales.py
```

The build script compiles both `.po` files to `.mo` and reports empty translations. It never overwrites the `.po` source files.

The header switches to the mobile drawer at 1120 px so long English/Russian labels do not overflow.
