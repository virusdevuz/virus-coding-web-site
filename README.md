# Virus-Coding

**Code • Build • Innovate**

Virus-Coding — Django 6 asosidagi to‘liq stack dasturlash ta’lim platformasi. Kurslar, darslar, 5 savolli testlar, brauzerda Pyodide/Web Worker/SQL.js orqali ishlaydigan Run, OnlineCompiler orqali server-side Submit, XP/rank himoyasi, leaderboard, 15 ta o‘yin, real-time chat, Q&A, sertifikatlar va Liquid Glass custom admin panel bitta loyihada birlashtirilgan.

Production: **https://coding.virusdev.uz** · Runner: **https://runner.virusdev.uz**

---

## 1. Nima ishlaydi

- 20 ta kurs: 10 frontend va 10 backend yo‘nalishida.
- 100 ta dars, har biri uchun 5 ta test savoli va 3 ta coding task.
- 500 quiz savoli, 300 coding task, 900 test case.
- XP, 13 rank, 15 achievement, global/haftalik/oylik va yo‘nalish leaderboardlari.
- Monaco Editor: Python, JavaScript, SQL, HTML va CSS. Brauzer **Run** (Pyodide/Web Worker/SQL.js WASM) va server-side **Submit** (OnlineCompiler.io) natijalari, terminal, preview, autosave va multiple tabs. Barcha testlar o‘tsa, vazifa avtomatik yopiladi va dars vazifalari ro‘yxatiga qaytadi.
- XP himoyasi: bir vazifa uchun XP faqat bir marta beriladi; qiyinlik o‘zgarsa ham reference_id bo‘yicha dublikat bloklanadi. Run mashqi XP bermaydi, XP faqat serverdagi yashirin testlar muvaffaqiyatli o‘tgach beriladi.
- 15 ta backend tomonida tekshiriladigan o‘yin, 45 level.
- Django Channels + Redis orqali global/private chat, real-time notifications va admin panel uchun WebSocket onlayn foydalanuvchilar hisoblagichi (registered/guest, tab dedupe, 30s TTL).
- O‘qituvchi kabineti: sinflar, 10 belgili taklif kodi, o‘quvchilar, kurs biriktirish, lesson/quiz/coding/custom topshiriqlar, deadline, baholash/izoh, CSV eksport, sinf e’lonlari, gradebook, ommaviy baholash, davomat va topshiriq shablonlari.
- Server monitoring: CPU/RAM/disk/load/uptime, Neon/TiDB latency, Redis/Celery holati, HTTP 4xx/5xx/response time va 7 kunlik cheklangan tarix.
- Private backup tizimi: pg_dump, media/config, SHA256 manifest, ixtiyoriy Fernet shifrlash, retention, admin tarixi va ixtiyoriy kunlik Celery schedule (`BACKUP_SCHEDULE_ENABLED`). Restore faqat CLI.
- PWA: manifest, service worker, install tugmasi, install analitikasi, xavfsiz offline sahifa va ixtiyoriy lokal offline dars snapshoti. Auth/admin/private sahifalar cache qilinmaydi.
- Announcement tizimi: audience, schedule, pin, dismiss, banner va admin CRUD.
- Q&A: savol, javob, ovoz, accepted answer, tag va report.
- Global qidiruv: kurs, dars, test, coding task, o‘yin, Q&A va ommaviy chat xabarlari.
- Privacy-friendly analytics: DAU/WAU/MAU, learning funnel, kurs completion, qidiruv va PWA install ko‘rsatkichlari.
- Chat: typing, reply, reaction, edit/delete, read receipt, @mention va 5 MB gacha himoyalangan private fayl biriktirish; xato quiz savollari uchun spaced-repetition review navbati.
- PDF sertifikat, QR verification va unikal certificate ID.
- Ommaviy profil: email, telefon, davlat, tug‘ilgan sana (voyaga yetmaganlarda oy/yil), daraja, sertifikatlar, tugatgan kurslar, bio va malakalar; aloqa ma’lumotlarini ko‘rsatish/yashirish sozlamasi.
- Profilda 6 oylik kunlik faollik heatmap’i (dars, test, coding, o‘yin va daqiqalar asosida); 6 oydan eski ma’lumotlar avtomatik tozalanadi.
- Ustoz bo‘lish anketasi: ism, familiya, tug‘ilgan sana, fan, tajriba, malaka, motivatsiya va pasportning old/orqa rasmlari; admin panelda “Ustozlikka nomzodlar” sahifasi, qabul qilish (avtomatik ustozlik huquqi) va sabab bilan rad etish; anketalar 3 oy saqlanadi.
- Bosh sahifa: platforma haqida to‘liq ma’lumot, kimlar uchun, 4 qadamli o‘quv yo‘li, kengaytirilgan imkoniyatlar, sertifikat/profil natijalari va yordam bo‘limlari; admin yoki control panel haqida matn yo‘q.
- “Amaliyot” va “Hamjamiyat” menyulari faqat tizimga kirgan foydalanuvchilarga ko‘rinadi; mehmonlarga Kurslar, Roadmap va Yordam ko‘rsatiladi.
- Django Allauth Google OAuth: rasmiy Google tugmasi, `openid email profile` scope, PKCE, state/CSRF, email bo‘yicha xavfsiz avtomatik bog‘lash, profil ulash/uzish va `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` env sozlamalari. Credentiallar bo‘lmasa tugma yashiriladi.
- Gmail SMTP email verification, 6 xonali hash qilingan kod, expiry, cooldown, attempt limiti.
- Ro‘yxatdan o‘tishda parol talablari ro‘yxati ko‘rsatiladi; bajarilgan talablar ustidan chiziq tortiladi.
- 320px’dan boshlab barcha ekranlarda responsive: hero dekorativ elementlari sahifani cho‘zmaydi, kichik ekranlarda sarlavha va navigatsiya moslashadi.
- Parolni tiklash emailidagi havola `SITE_URL` va so‘rov hosti asosida quriladi; localhost porti tushib qolish muammosi tuzatilgan. Boshqa qurilmadan ochish uchun `SITE_URL` public domenga sozlanishi kerak.
- Barcha avtomatik emaillar (parol tiklash, tasdiqlash kodi, xavfsizlik ogohlantirishi, SMTP test) sayt dizayniga mos HTML shablonida: logo, sayt nomi, slogan, gradient, CTA, maxfiylik/yordam havolalari va matnli alternativ.
- Django i18n: 3 til — o‘zbek (default), ingliz va rus — to‘liq UI katalogi, native til nomlari, foydalanuvchi tili sozlamasi va barcha curriculum kontenti uchun bazadagi tarjimalar.
- Strict dual database health mode: Neon yoki TiDB uzilsa HTTP 503 maintenance sahifasi, yozish operatsiyalari bloklanadi, health endpointlar ishlashda davom etadi.
- Custom `/control-panel/` paneli: RBAC, kontent CRUD, kurs tarjimalari, rejalashtirilgan texnik xizmat, moderatsiya, XP boshqaruvi, monitoring, audit va sayt sozlamalari.

## 2. Arxitektura

```text
Django 6 / ASGI
├── Neon PostgreSQL      → User, sessions, EmailAddress, OAuth, login history, verification codes
├── TiDB PostgreSQL wire → courses, lessons, quizzes, coding, progress, XP, chat, Q&A, games, certificates
├── Redis                → cache, Channels channel layer, Celery broker/results
├── Celery worker + beat → health snapshots va background jobs
├── ASGI keepalive       → DB health, 40 daqiqalik cache refresh
├── Monaco CDN           → brauzerdagi editor
├── Browser runner        → runner.virusdev.uz: Pyodide, JS Web Worker, SQL.js WASM
├── Submit API            → OnlineCompiler.io Judge0-compatible, hidden testlar
└── Nginx                 → coding vhost + runner static + avatar bind mount
```

Neon va TiDB o‘rtasida **ForeignKey yo‘q**. Har bir foydalanuvchining UUID identifikatori TiDB yozuvlarida `user_uuid` sifatida saqlanadi. Cross-database bog‘lanishlar faqat service-layer validation orqali tekshiriladi.

Batafsil: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/DATABASE.md`](docs/DATABASE.md), [`docs/SECURITY.md`](docs/SECURITY.md), [`docs/LANGUAGES.md`](docs/LANGUAGES.md).

## 3. Talablar

- Python 3.13+ (loyiha Python 3.15 muhitida ham tekshirilgan)
- Node.js 20+ — faqat lokal legacy subprocess execution uchun; VPS browser runner serverda Node talab qilmaydi
- Redis 7+ — Channels, cache va Celery uchun
- Neon PostgreSQL endpoint
- TiDB Cloud PostgreSQL-compatible endpoint
- Gmail App Password (production email uchun)
- Google OAuth Client ID/Secret (Google kirish uchun)
- Docker va Docker Compose plugin (production uchun)
- Nginx + Let's Encrypt (VPS TLS va runner uchun)
- `pg_dump` (backup uchun)

> **Muhim:** loyiha SQLite fallback’dan foydalanmaydi. `STRICT_DATABASE_MODE=True` bo‘lganda ikkala baza ham majburiy.

## 4. Lokal o‘rnatish (Windows / PowerShell)

### 4.1. Tez yo‘l

```powershell
cd C:\Users\virus\Desktop\virus-coding
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -r requirements-dev.txt
Copy-Item .env.example .env
notepad .env
```

`.env` ichida kamida quyidagilarni to‘ldiring:

```dotenv
TIDB_DATABASE_URL=postgresql://.../postgres?sslmode=require
NEON_DATABASE_URL=postgresql://.../neondb?sslmode=require&channel_binding=require
EMAIL_HOST_USER=your-gmail-address@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
DEFAULT_FROM_EMAIL="Virus-Coding <your-gmail-address@gmail.com>"
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...
```

So‘ng:

```powershell
python manage.py migrate --database=auth
python manage.py migrate --database=default
python manage.py seed_platform
python manage.py warm_databases
python manage.py createsuperuser
python -m uvicorn config.asgi:application --host 127.0.0.1 --port 8000 --reload
```

Yoki tayyor skriptlardan foydalaning:

```powershell
.\scripts\setup.ps1 -InstallRedis
.\scripts\run_dev.ps1 -Worker
```

`setup.ps1` Redis portable Windows build’ini `tools/redis/` ichiga yuklashi mumkin. Docker o‘rnatilgan muhitda `docker compose up --build` ishlatish mumkin.

### 4.2. Redis

Windows’da eng oson variant — `scripts\setup.ps1 -InstallRedis`. Skript portable **Redis 8.12.1** yuklaydi; Celery uchun kamida Redis **6.2** talab qilinadi, production uchun Redis 7+ ishlatiladi. Linux/Docker:

```bash
redis-server --port 6379
```

Redis javob bermasa, chat, cache va Celery ishlamaydi. Bu holatda sayt baza holatini “up” deb ko‘rsatmaydi; monitoring sahifasida Redis holati alohida ko‘rinadi.

### 4.3. Ikkala bazani migratsiya qilish

Django bitta loyihada ikkita database alias’dan foydalanadi:

```powershell
python manage.py migrate --database=auth
python manage.py migrate --database=default
```

Router auth jadvallarini faqat `auth` aliasiga, platforma jadvallarini faqat `default` aliasiga yaratadi. Har doim ikkala command’ni ishga tushiring. `scripts/check_connections.py` real wire-protocol ulanishini tekshiradi:

```powershell
python scripts/check_connections.py
```

## 5. Muhit o‘zgaruvchilari

To‘liq namuna `.env.example` ichida. Asosiy qiymatlar:

| Variable | Vazifa |
|---|---|
| `DJANGO_SECRET_KEY` | Production random secret |
| `DEBUG` | Lokal `True`, production `False` |
| `TIDB_DATABASE_URL` | Main platforma bazasi |
| `NEON_DATABASE_URL` | Auth bazasi |
| `EMAIL_*` | Gmail SMTP |
| `GOOGLE_CLIENT_ID/SECRET` | Google OAuth |
| `REDIS_URL` | Cache va Channels |
| `CELERY_BROKER_URL` | Celery broker |
| `CODE_EXECUTION_MODE` | Submit uchun `judge0`; lokal testlar uchun `local` |
| `CODE_EXECUTION_API_URL` | `https://api.onlinecompiler.io/api/judge0` |
| `CODE_EXECUTION_API_KEY` | OnlineCompiler API key (faqat Submit) |
| `CODE_EXECUTION_MAX_OUTPUT` | Output limit (default 20000) |
| `CODE_EXECUTION_RATE_LIMIT` | Submit rate limit (default 30/min) |
| `SITE_URL` | Public canonical URL; email va QR havolalari |
| `HOST_METRICS_PATH` | Optional read-only host metrics JSON path |
| `BACKUP_ROOT` | Private backup storage (outside media/static) |
| `BACKUP_ENCRYPTION_KEY` | Optional Fernet key; never commit |
| `BACKUP_DAILY_RETENTION` | Daily backup count (default 7) |
| `BACKUP_WEEKLY_RETENTION` | Weekly backup count (default 4) |
| `BACKUP_MONTHLY_RETENTION` | Monthly backup count (default 3) |
| `PG_DUMP_BIN` | pg_dump executable path |
| `SEO_BASE_URL` | Canonical SEO domeni (`https://coding.virusdev.uz`) |
| `GOOGLE_SITE_VERIFICATION` | Search Console meta tokeni |
| `PRIVATE_MEDIA_ROOT` | Teacher passport private storage |
| `STRICT_DATABASE_MODE` | Baza uzilishida fail-closed |
| `DATABASE_HEALTH_CHECK_INTERVAL` | Health interval |
| `DB_POOL_*` | psycopg connection pool |

Hech qanday secretni sourcega yozmang. `.env` `.gitignore` ichida.

### 5.1. Tillar va kontent tarjimasi

Platformada faqat uchta til bor: **o‘zbek (default), ingliz va rus**. Eski 15 til kataloglari va ularga tegishli kodlar olib tashlangan.

UI matnlari `locale/en` va `locale/ru` kataloglarida. Kurs, dars, test savollari, coding vazifalari, o‘yinlar, FAQ, rank va achievementlar bazada saqlanadi; ularning ingliz/ruscha versiyalarini yaratish uchun:

```powershell
python manage.py translate_content --language en --language ru
```

Buyruq Google Translate orqali kontentni tarjima qiladi, kod bloklarini himoya qiladi va natijani `TranslationEntry` jadvalida keshlaydi. Buyruqni qayta ishga tushirish xavfsiz — mavjud tarjimalar o‘tkazib yuboriladi. Tarjimadan keyin `cache` tozalanadi; sahifalarni yangilang.

Agar `.env` da `GOOGLE_TRANSLATE_API_KEY` bo‘lsa, Google Cloud Translation API ishlatiladi; bo‘lmasa, command Google’ning bepul ommaviy endpointidan foydalanadi. Mashina tarjimasi sifatini native speaker bilan tekshirish tavsiya etiladi.

Admin panel → **Tarjima** bo‘limi orqali har bir kursning ingliz/ruscha tarjimalarini qo‘lda tahrirlash mumkin: kurs nomi/tavsifi, modullar, darslar, testlar, savollar/javoblar va coding vazifalari. Bo‘sh maydonlar o‘zbekcha asl matnga avtomatik qaytadi. Sahifa `TranslationEntry` hamda legacy `CourseTranslation`/`LessonTranslation` yozuvlarini sinxron yangilaydi va saqlashdan keyin content cache’ni tozalaydi.

## 6. Google OAuth

1. Google Cloud Console → Credentials → OAuth 2.0 Client (Web application).
2. Authorized JavaScript origin: `https://coding.virusdev.uz`.
3. Authorized redirect URI (production, aynan shu):
   ```text
   https://coding.virusdev.uz/accounts/google/login/callback/
   ```
   Local test uchun qo‘shimcha:
   ```text
   http://127.0.0.1:8000/accounts/google/login/callback/
   ```
4. `.env` faqat hostda saqlanadi (Git’ga tushmaydi):
   ```dotenv
   GOOGLE_CLIENT_ID=...
   GOOGLE_CLIENT_SECRET=...
   ```
   Client Secret’ni source code, README, chat, log yoki commit’ga yozmang.
5. Serverni qayta ishga tushiring. Login/registratsiya sahifasida rasmiy Google logotipi bilan tugma faollashadi.

Oqim xavfsizligi: `django-allauth` OAuth `state` qiymatini tekshiradi, PKCE (`S256`) ishlatiladi, login faqat POST orqali boshlanadi, CSRF himoyasi `SOCIALACCOUNT_LOGIN_ON_GET=False` bilan saqlanadi. So‘raladigan scope’lar faqat `openid`, `email` va `profile`. Google access/refresh tokenlari saqlanmaydi (`SOCIALACCOUNT_STORE_TOKENS=False`).

Mavjud email/parol hisobiga ega foydalanuvchi Google’da tasdiqlangan bir xil email bilan kirsa, hisob avtomatik bog‘lanadi. Administrator/`is_staff`/`is_superuser` hisoblari bundan mustasno: ular avval parol bilan kirib, **Sozlamalar → Xavfsizlik → Google hisobini ulash** orqali qo‘lda bog‘laydi. Google akkauntni shu bo‘limda xavfsiz uzish mumkin; oxirgi kirish usuli bo‘lsa, uzish bloklanadi.

Maxfiylik siyosati va foydalanish shartlari: `/privacy/` va `/terms/`. Ular Google API Services User Data Policy, Limited Use, saqlash muddatlari, eksport va o‘chirish tartibini qamrab oladi va autentifikatsiyasiz ochiladi.

## 7. Gmail orqali 6 xonali tasdiqlash kodi

- Gmail akkauntda 2FA yoqilgan bo‘lishi kerak.
- Google Account → Security → App passwords orqali alohida app password yarating.
- `.env`:
  ```dotenv
  EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
  EMAIL_HOST=smtp.gmail.com
  EMAIL_PORT=587
  EMAIL_USE_TLS=True
  EMAIL_HOST_USER=4school.uz@gmail.com
  EMAIL_HOST_PASSWORD=16-belgili-app-password
  DEFAULT_FROM_EMAIL="Virus-Coding <4school.uz@gmail.com>"
  ```

Kod 6 xonali, 5 daqiqa amal qiladi, 60 soniya cooldown, 5 urinish limiti va Argon2 bilan hash qilinadi. Kod DB’da plaintext saqlanmaydi va ishlatilgandan keyin qayta ishlamaydi.

**Hozirgi holat:** `EMAIL_HOST_USER=4school.uz@gmail.com` va ishlaydigan App Password `.env` da sozlangan. Control panel test emaili va haqiqiy tasdiqlash kodi Gmail inboxda topildi. Gmail App Password bekor qilinsa yoki SMTP autentifikatsiya to‘xtasa, Google Account → Security → App passwords orqali yangi parol yaratib, `.env` dagi `EMAIL_HOST_PASSWORD` ni yangilang va `/control-panel/email/` orqali test qiling. Kod oqimi `locmem` email backend bilan avtomatik testda ham tasdiqlangan.

## 8. Redis, Channels va Celery

Chat va notifications WebSocket orqali ishlaydi. Lokal serverda **Uvicorn** ishlatiladi; oddiy Django `runserver` WebSocketni ko‘tarmaydi.

```powershell
python -m uvicorn config.asgi:application --host 127.0.0.1 --port 8000
```

Celery:

```powershell
python -m celery -A config worker -l info --pool=solo
python -m celery -A config beat -l info --schedule logs/celerybeat-schedule
```

Celery beat har daqiqada health snapshot yozadi va Neon/TiDB compute’ni ushlab turadi. Har kuni soat 03:20 da 6 oylik faollik oynasidan tashqaridagi `DailyActivity` yozuvlari avtomatik tozalanadi; qo‘lda tekshirish uchun `python manage.py purge_activity --dry-run` ishlatiladi. Har kuni soat 03:35 da 3 oydan eski ustozlik anketalari va ularning pasport rasmlari o‘chiriladi (`python manage.py purge_teacher_applications`). Pasport fayllari `private_media/` da saqlanadi va ommaviy media URL orqali emas, faqat egasi yoki administrator uchun protected view orqali beriladi. Productionda worker va beat alohida container sifatida ishga tushadi.

## 9. Run va Submit (code execution)

### Browser Run

Editor’dagi **Run** tugmasi kodni serverga yubormaydi. U `https://runner.virusdev.uz/sandbox.html` ichidagi sandbox iframe’da ishlaydi:

- **Python** — Pyodide (WASM) Web Worker ichida;
- **JavaScript** — alohida Web Worker;
- **SQL** — SQL.js (WASM) va vaqtinchalik in-memory baza;
- **HTML/CSS** — faqat preview, kod bajarilmaydi.

Runner assetlari `static/runner/` ichida: `sandbox.html`, `sandbox.js`, `workers/` va `vendor/pyodide|sqljs`. VPS’da ular `/var/www/virus-coding-runner` ga joylashtiriladi; Nginx config `deploy/vps/nginx/virus-runner.conf`. Iframe `sandbox="allow-scripts"`, CSP faqat runner domeniga ruxsat beradi. Run uchun stdin 8 KB, kod 50 KB, natija 20 KB va 75 soniya timeout limitlari bor. **Run XP bermaydi** va serverdagi yashirin testlarni almashtirmaydi.

### Server Submit

Faqat vazifa topshirilganda **Submit** ishlatiladi. Kod, test inputlari va natijalar OnlineCompiler.io’ning Judge0-compatible API’siga yuboriladi:

```dotenv
CODE_EXECUTION_MODE=judge0
CODE_EXECUTION_API_URL=https://api.onlinecompiler.io/api/judge0
CODE_EXECUTION_API_KEY=...
CODE_EXECUTION_MAX_OUTPUT=20000
CODE_EXECUTION_RATE_LIMIT=30
```

- API manzili aynan yuqoridagi qiymat bo‘lishi tekshiriladi; boshqa URL qabul qilinmaydi.
- Global daqiqalik limit va 2 parallel slot Redis lock orqali boshqariladi; band bo‘lsa foydalanuvchiga xabar qaytadi.
- Python/JavaScript uchun Judge0 language ID’lari `113`/`102`; SQL submit vaqtinchalik SQLite’da faqat `SELECT`/`WITH` orqali bajariladi.
- Kod va test ma’lumotlari OnlineCompiler.io’da **365 kungacha** saqlanishi mumkin. UI’da foydalanuvchidan tasdiqlash olinadi; parol, API kaliti va shaxsiy ma’lumotlarni kiritmaslik ogohlantiriladi.
- Nginx `POST /api/coding/submit/` uchun rate/connection limit qo‘yadi; `GET /api/coding/run/` tashqaridan **503** bilan yopilgan.
- XP faqat barcha yashirin testlar muvaffaqiyatli o‘tgach, serverdagi idempotent `award_xp()` orqali beriladi. Bir vazifa uchun reference_id bo‘yicha ikkinchi XP berilmaydi.

### Lokal test/legacy fallback

`CODE_EXECUTION_MODE=local` va `DEBUG=True` bo‘lganda Python/JavaScript alohida bolalar jarayonlarida, SQL in-memory SQLite sandboxda bajariladi. Bu rejim faqat lokal test va legacy fallback uchun; productionda browser Run + OnlineCompiler Submit ishlatiladi. `DEBUG=False` bo‘lganda lokal execution avtomatik bloklanadi.

Batafsil xavfsizlik: [`docs/SECURITY.md`](docs/SECURITY.md).

## 10. Testlar

Testlar ikkala PostgreSQL test bazasida ishlaydi va production bazalarga tegmaydi:

- Lokal test bazalari: `test_virus_coding_main`, `test_virus_coding_auth`.
- Testda psycopg pool o‘chiriladi.
- Testda cache locmem, Channels in-memory, email locmem ishlatiladi.

```powershell
python manage.py test --keepdb -v 2
python manage.py audit_content --execute-solutions
python manage.py translate_content --language en --language ru
```

Oxirgi jamlangan natija: **148 test o‘tdi, 0 xato** (to‘rtta guruhda: 53 + 41 + 42 + 12; barcha 15 test moduli). Har bir guruh `--keepdb` bilan izolyatsiyalangan `test_virus_coding_main` / `test_virus_coding_auth` bazalarida ishga tushirildi; production jadvallariga yozilmadi. Bundan tashqari **300/300 reference solution 900 test case** bo‘yicha muvaffaqiyatli tekshirilgan.

Qamrov: registration, login, 2FA, email verification va branded reset email, router, health/503, scheduled maintenance, quiz grading, progress, review queue/spaced repetition, browser runner/OnlineCompiler submit guardlari, XP idempotency, leaderboard, game scoring, chat permissions, mute countdown, @mention va private attachment, account deletion/anonymisation, real-time presence (restart-safe), server monitoring, backup dry-run, teacher classes/gradebook/attendance/templates, report assignment/events/dedupe, global search, hreflang, PWA install analytics/offline snapshot, analytics funnel, announcements, XSS, admin RBAC/bulk actions/audit filters, barcha control-panel sahifalari/kontent formalari, course translation editor, uch til (uz/en/ru), responsive CSS contract, certificate PDF/verification, teacher applications va unauthenticated WebSocket.

Batafsil: [`docs/TESTING.md`](docs/TESTING.md).

## 11. Health va maintenance

| Endpoint | Ma’nosi |
|---|---|
| `/health/live/` | Process tirik bo‘lsa 200 |
| `/health/ready/` | Ikkala baza tayyor bo‘lsa 200, aks holda 503 |
| `/health/` | Sanitized health JSON (Redis holati ham) |

Baza uzilishida:

- barcha dynamic HTTP so‘rovlar 503 maintenance sahifasini oladi;
- login/register va barcha yozish amallari bloklanadi;
- WebSocket xabar yozishlari tekshiruvdan o‘tmaydi;
- hech qanday SQLite yoki stale cache fallback ishlamaydi;
- health endpointlar javob berishda davom etadi;
- aloqa tiklangach keyingi health interval ichida sayt normal holatga qaytadi.

Database maintenance sahifasi: `/database-maintenance/` (faqat monitoring ruxsatli panel foydalanuvchilari uchun).

Rejalashtirilgan texnik xizmat: **Control Panel → Texnik xizmat** (`/control-panel/service-mode/`). U yerda rejimni yoqish, boshlanish/tugash vaqtini yoki davomiylikni daqiqalarda belgilash, foydalanuvchi xabarini yozish mumkin. Vaqt tugagach sayt avtomatik normal holatga qaytadi. Admin panel, login va health endpointlar texnik xizmat paytida ham ochiq qoladi.

## 12. Custom admin panel

`/control-panel/`

Rollar:

- Superuser — Django flagi, to‘liq huquq
- Administrator — custom control panelning barcha bo‘limlari
- Teacher — kurs arizasi yaratish va o‘z arizasini tahrirlash
- Student — o‘qish, test, coding, chat, Q&A va sertifikatlar

Ruxsat server-side tekshiriladi. URL’ni bilish kirish huquqini bermaydi. Panelda:

- overview va haqiqiy statistik chartlar
- user role/active management
- course/module/lesson/quiz/question/answer/task/test-case/game/achievement/rank CRUD
- chat moderatsiya, mute va flagged messages
- reportlar va Q&A moderatsiyasi
- support inbox
- sertifikat revoke/restore
- real-time announcements
- site settings
- **Texnik xizmat**: boshlanish/tugash vaqti yoki daqiqalarda davomiylik bilan rejalashtirilgan rejim; vaqt tugagach avtomatik qaytadi
- email holati va test email
- dedicated **Tarjima** section: edit English/Russian translations for every course, module, lesson, quiz, question, answer and coding task with automatic Uzbek-source fallback
- low-level language and `TranslationEntry` management
- database monitoring va maintenance
- security/audit logs
- XP adjustment (audit logged)

Tayyor owner administrator:

- username: `admin`
- email: `virusdev.uz@gmail.com`
- boshlang‘ich parol: `logs/initial_admin_password.txt` (gitignored)

Birinchi kirishdan keyin parolni **Settings → Xavfsizlik** bo‘limida almashtiring va boshlang‘ich parol faylini o‘chiring.

Yangi admin kerak bo‘lsa:

```powershell
python manage.py createsuperuser
```

Keyin `/control-panel/` ga kiring.

## 13. Docker va VPS deployment

### Lokal Docker

```bash
cp .env.example .env
# .env ni to‘ldiring; secretlarni commit qilmang
docker compose up --build
docker compose exec web python manage.py migrate --database=auth
docker compose exec web python manage.py migrate --database=default
docker compose exec web python manage.py seed_platform
docker compose exec web python manage.py warm_databases
```

### VPS compose layering

VPS’da asosiy compose fayl quyidagi overlay’lar bilan ishlatiladi:

```bash
docker compose \
  -f docker-compose.yml \
  -f docker-compose.production.yml \
  -f docker-compose.image.yml \
  -f docker-compose.storage.yml \
  -f docker-compose.vps.yml \
  config
```

- `docker-compose.image.yml` — build qilingan `virus-coding-web:latest` image.
- `docker-compose.storage.yml` — `app_logs`, `private_media` volume’lari; teacher passport fayllari public media’ga chiqmaydi.
- `docker-compose.vps.yml` — Django `127.0.0.1:8001`, `CODE_EXECUTION_MODE=judge0`, memory/CPU/PID limitlari.
- `docker-compose.vps.yml` Nginx’dan oldin turadi; Django porti tashqariga ochilmaydi.

### Nginx, TLS va avatar mount

- App vhost: `deploy/nginx.conf` (VPS `/etc/nginx/sites-available/virus-coding`).
- Runner vhost: `deploy/vps/nginx/virus-runner.conf`.
- Rate-limit zone: `deploy/vps/nginx/virus-coding-limits.conf`.
- Let’s Encrypt reload hook’lari: `deploy/vps/letsencrypt-hooks/`.
- Avatar bind mount: `/var/lib/docker/volumes/virus-coding_media/_data/avatars` → `/var/www/virus-coding-avatars` (read-only). Nginx faqat `/media/avatars/` ni beradi; qolgan `/media/` 404.
- Runner assetlari `static/runner/` dan `/var/www/virus-coding-runner` ga deploy qilinadi.
- SSL private key’lari, ACME account ma’lumotlari va `.env` hech qachon commit qilinmaydi.

Batafsil: [`deploy/vps/README.md`](deploy/vps/README.md).

### Production eslatmalari

- `SITE_URL=https://coding.virusdev.uz`, `CSRF_TRUSTED_ORIGINS=https://coding.virusdev.uz`.
- `CODE_EXECUTION_MODE=judge0` va OnlineCompiler API key faqat VPS `.env` da.
- Browser Run uchun `runner.virusdev.uz` sertifikati va Nginx config kerak.
- `PRIVATE_MEDIA_ROOT` Docker’da `/app/private_media`; host volume bilan saqlanadi.
- Deploydan oldin `python manage.py check`, `makemigrations --check`, testlar va health tekshiriladi.

## 14. Backup

```powershell
.\scripts\backup_databases.ps1
```

Linux:

```bash
bash scripts/backup_databases.sh
```

Backup fayllari `backups/` ichida, commit qilinmaydi.

## 15. Bilinadigan cheklovlar

- Gmail SMTP `4school.uz@gmail.com` orqali ishlaydi; control panel test xati va haqiqiy tasdiqlash kodi Gmail inboxdan topildi. App Password faqat `.env` da saqlanadi.
- Google OAuth kodi va lokal env sozlamalari tayyor; productionda haqiqiy Google consent oqimi deploydan keyin Google Console client’i bilan bir marta tasdiqlanishi kerak. Client Secret faqat host `.env` da.
- Submit tashqi OnlineCompiler.io API’siga bog‘liq. API key yoki URL noto‘g‘ri bo‘lsa, Submit ishlamaydi; browser Run va HTML/CSS preview mustaqil ishlaydi. VPS `.env` dagi key hech qachon repo’ga yozilmaydi.
- Browser Run Pyodide/SQL.js WASM yuklaydi; birinchi ochilishda runner assetlari (~12 MB) cache’lanadi. Sekin internetda Run kechikishi mumkin, lekin server yuki kamayadi.
- Run faqat 3 ta ko‘rinadigan namuna testni brauzerda tekshiradi va XP bermaydi; haqiqiy baholash Submit’dagi yashirin testlarda bo‘ladi.
- App lokal, database’lar esa AQSh (TiDB) va Yevropa (Neon) regionida. Har bir warm SQL so‘rovi ~170–500 ms oladi; Neon uzoq idle bo‘lsa cold start 30+ soniya bo‘lishi mumkin. Hozir `cached_db` sessiyalar, 30 daqiqalik user/profile cache, public sahifalar uchun 1 soatlik cache va 40 daqiqalik background refresh ishlaydi. Eng tez lokal tajriba uchun ikkala URLni lokal PostgreSQL’ga qarating yoki ilovani database’lar yaqinida hosting qiling.
- Barcha kurs, modul, dars, test savoli/javobi, coding vazifasi, o‘yin, FAQ, rank va achievement kontenti ingliz va rus tillariga `translate_content` orqali tarjima qilingan va `TranslationEntry` jadvalida saqlanadi. Yangi admin kontenti qo‘shilganda buyruq qayta ishga tushirilishi kerak.
- UI qobig‘i va email shablonlari (navigatsiya, sahifa sarlavhalari, tugmalar, auth, dashboard, chat, games, leaderboard, 503, tasdiqlash/parol tiklash xatlari) o‘zbek, ingliz va rus tillarida tarjima qilingan. Chat xabarlari, foydalanuvchi savol-javoblari va username kabi user-generated matnlar tarjima qilinmaydi. Ilova ichidagi bildirishnomalar yaratilgan paytdagi faol tilni saqlaydi; eski bildirishnomalar keyin avtomatik qayta tarjima qilinmaydi. Mashina tarjimalarini native speaker ko‘rib chiqishi tavsiya etiladi.
- Browser sandbox OS-level tarmoq izolyatsiyasi emas; iframe sandbox, CSP va runner Nginx cheklovlari bilan himoyalangan. Maxfiy ma’lumotlarni kodga kiritmaslik UI’da ogohlantiriladi.

Batafsil holat: [`PROJECT_STATUS.md`](PROJECT_STATUS.md).

## 16. Foydali commandlar

```powershell
python manage.py check
python manage.py check --deploy
python manage.py makemigrations --check
python manage.py seed_platform
python manage.py warm_databases
python manage.py warm_databases --loop --interval 45
python manage.py collectstatic --noinput
python scripts\build_locales.py
python manage.py reset_platform --dry-run
python manage.py reset_platform --confirm
```

`reset_platform` faqat `admin` hisobini qoldiradi va foydalanuvchi aktivligi, xabarlar, sertifikatlar, sessiyalar, reportlar va loglarni tozalaydi. Kurslar, testlar, coding vazifalar, o‘yinlar, ranklar, achievementlar va tarjimalar tegilmaydi. Avval `--dry-run` bilan tekshiring; haqiqiy tozalash uchun `--confirm` qo‘shing.

## 17. SEO va indeksatsiya

- Canonical domen: `https://coding.virusdev.uz` (`SEO_BASE_URL`).
- Dinamik sitemap: `https://coding.virusdev.uz/sitemap.xml` — home, kurslar, roadmap’lar, coding challenges, games katalogi, barcha published kurs va darslar.
- `robots.txt`: `https://coding.virusdev.uz/robots.txt` — admin, auth, dashboard, profil, chat, API, sertifikat, editor, qidiruv, health va boshqa shaxsiy yo‘llar yopilgan.
- Barcha public sahifalarda canonical, meta description, Open Graph, Twitter card va JSON-LD (WebSite, EducationalOrganization, Course, LearningResource, FAQPage) mavjud.
- `admin`, `control-panel`, API, chat, dashboard va shaxsiy sahifalarda `X-Robots-Tag: noindex, nofollow, noarchive` va meta robots noindex.
- Google Search Console tasdiqlash uchun `.env`:

```dotenv
SEO_BASE_URL=https://coding.virusdev.uz
GOOGLE_SITE_VERIFICATION=google-search-console-token
```

Keyin `https://coding.virusdev.uz/sitemap.xml` ni Search Console → Sitemaps bo‘limiga qo‘shing. Domain mulkini DNS yoki HTML meta token orqali tasdiqlash mumkin. Maxfiy token source kodga yozilmaydi.

- Mobil moslashuvchanlik va tezlik uchun mavjud responsive CSS, statik assetlar, lazy media va CDN preconnect’lar saqlangan; SEO matni sahifaning ko‘rinadigan qismida, foydalanuvchiga foydali ko‘rinishda joylashtirilgan.
- SEO testlari: `python manage.py test tests.test_seo`.

## 18. Litsenziya / egalik

Virus-Coding nomi, logotipi va ushbu loyiha fayllari foydalanuvchining loyihasi doirasida taqdim etiladi.

## 19. Muallif / sayt egasi

- **VirusDev** — [virusdev.uz](https://virusdev.uz/)
- Email: [virusdev.uz@gmail.com](mailto:virusdev.uz@gmail.com)
- GitHub: [github.com/virusdevuz](https://github.com/virusdevuz)
- Telefon: [+998 (50) 716-47-41](tel:+998507164741)
