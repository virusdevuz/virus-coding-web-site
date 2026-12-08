# Virus-Coding

**Code • Build • Innovate**

Virus-Coding — Django 6 asosidagi to‘liq stack dasturlash ta’lim platformasi. Kurslar, darslar, 5 savolli testlar, serverda tekshiriladigan coding vazifalar, XP/rank tizimi, leaderboard, 15 ta o‘yin, real-time chat, Q&A, sertifikatlar va Liquid Glass custom admin panel bitta loyihada birlashtirilgan.

---

## 1. Nima ishlaydi

- 20 ta kurs: 10 frontend va 10 backend yo‘nalishida.
- 100 ta dars, har biri uchun 5 ta test savoli va 3 ta coding task.
- 500 quiz savoli, 300 coding task, 900 test case.
- XP, 13 rank, 15 achievement, global/haftalik/oylik va yo‘nalish leaderboardlari.
- Monaco Editor: Python, JavaScript, SQL, HTML va CSS. Server-side test natijalari, terminal, preview, autosave va multiple tabs. Barcha testlar o‘tsa, vazifa avtomatik yopiladi va dars vazifalari ro‘yxatiga qaytadi.
- 15 ta backend tomonida tekshiriladigan o‘yin, 45 level.
- Django Channels + Redis orqali global/private chat va real-time notifications.
- Q&A: savol, javob, ovoz, accepted answer, tag va report.
- PDF sertifikat, QR verification va unikal certificate ID.
- Ommaviy profil: email, telefon, davlat, tug‘ilgan sana (voyaga yetmaganlarda oy/yil), daraja, sertifikatlar, tugatgan kurslar, bio va malakalar; aloqa ma’lumotlarini ko‘rsatish/yashirish sozlamasi.
- Profilda 6 oylik kunlik faollik heatmap’i (dars, test, coding, o‘yin va daqiqalar asosida); 6 oydan eski ma’lumotlar avtomatik tozalanadi.
- Ustoz bo‘lish anketasi: ism, familiya, tug‘ilgan sana, fan, tajriba, malaka, motivatsiya va pasportning old/orqa rasmlari; admin panelda “Ustozlikka nomzodlar” sahifasi, qabul qilish (avtomatik ustozlik huquqi) va sabab bilan rad etish; anketalar 3 oy saqlanadi.
- Bosh sahifa: platforma haqida to‘liq ma’lumot, kimlar uchun, 4 qadamli o‘quv yo‘li, kengaytirilgan imkoniyatlar, sertifikat/profil natijalari va yordam bo‘limlari; admin yoki control panel haqida matn yo‘q.
- “Amaliyot” va “Hamjamiyat” menyulari faqat tizimga kirgan foydalanuvchilarga ko‘rinadi; mehmonlarga Kurslar, Roadmap va Yordam ko‘rsatiladi.
- Django Allauth Google OAuth integratsiyasi mavjud; `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` berilmaguncha Google tugmasi o‘chirilgan (blocker).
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
└── Code execution
    ├── local DEBUG-only sandbox: alohida subprocess + timeout/memory/output limit
    ├── production: Judge0 yoki boshqa izolatsiyalangan execution service
    └── SQL: izolatsiyalangan in-memory test bazasi
```

Neon va TiDB o‘rtasida **ForeignKey yo‘q**. Har bir foydalanuvchining UUID identifikatori TiDB yozuvlarida `user_uuid` sifatida saqlanadi. Cross-database bog‘lanishlar faqat service-layer validation orqali tekshiriladi.

Batafsil: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/DATABASE.md`](docs/DATABASE.md), [`docs/SECURITY.md`](docs/SECURITY.md), [`docs/LANGUAGES.md`](docs/LANGUAGES.md).

## 3. Talablar

- Python 3.13+ (loyiha Python 3.15 muhitida ham tekshirilgan)
- Node.js 20+ — JavaScript sandbox uchun
- Redis 7+ — Channels, cache va Celery uchun
- Neon PostgreSQL endpoint
- TiDB Cloud PostgreSQL-compatible endpoint
- Gmail App Password (production email uchun)
- Google OAuth Client ID/Secret (Google kirish uchun)
- Docker va Docker Compose (production uchun tavsiya etiladi)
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
EMAIL_HOST_USER=4school.uz@gmail.com
EMAIL_HOST_PASSWORD=Gmail-App-Password
DEFAULT_FROM_EMAIL="Virus-Coding <4school.uz@gmail.com>"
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
| `CODE_EXECUTION_MODE` | `local` (faqat DEBUG) yoki `judge0` |
| `CODE_EXECUTION_API_URL/KEY` | Judge0 |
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

1. Google Cloud Console’da OAuth 2.0 Client yarating.
2. Authorized redirect URI:
   ```text
   http://127.0.0.1:8000/auth/social/google/login/callback/
   ```
   Productionda:
   ```text
   https://your-domain.example/auth/social/google/login/callback/
   ```
3. `.env` ga `GOOGLE_CLIENT_ID` va `GOOGLE_CLIENT_SECRET` kiriting.
4. Serverni qayta ishga tushiring. Login sahifasida Google tugmasi faollashadi.

Credentiallar mavjud bo‘lmasa, UI Google tugmasini ko‘rsatmaydi va aniq “konfiguratsiya kutilmoqda” xabarini beradi. Bu holat PROJECT_STATUS’da blocker sifatida qayd etiladi.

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

## 9. Code execution

### Lokal

`CODE_EXECUTION_MODE=local`, `DEBUG=True` bo‘lganda Python va JavaScript alohida bolalar jarayonlarida bajariladi:

- wall-clock timeout
- memory limit / monitor
- output limit
- read-only-ish temporary directory
- tozalangan environment (DB/SMTP secretlar berilmaydi)
- process tree kill
- no `eval()` / `exec()` in Django process

SQL faqat in-memory SQLite sandboxda, faqat bitta `SELECT`/`WITH` so‘rovi bilan bajariladi. Production baza hech qachon foydalanuvchi query’sini qabul qilmaydi.

### Production

`DEBUG=False` bo‘lganda lokal execution avtomatik bloklanadi va editor 503 qaytaradi. Productionda Judge0 yoki boshqa izolatsiyalangan execution service ulanishi **majburiy**:

```dotenv
CODE_EXECUTION_MODE=judge0
CODE_EXECUTION_API_URL=https://judge0.example/api
CODE_EXECUTION_API_KEY=...
```

Bu tashqi konfiguratsiya hozircha berilmagan — `PROJECT_STATUS.md` dagi blocker.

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

Oxirgi lokal natija: **61 test o‘tdi, 0 xato**; barcha **300 reference solution 900 test case** bo‘yicha muvaffaqiyatli tekshirildi.

Qamrov: registration, login, 2FA, email verification, password reset, router, health/503, scheduled maintenance, quiz grading, progress, code execution, XP idempotency, leaderboard, game scoring, chat permissions, XSS, admin RBAC, course translation editor, uch til (uz/en/ru), responsive CSS contract, certificate PDF/verification va unauthenticated WebSocket.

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

## 13. Docker

Lokal Docker:

```bash
cp .env.example .env
# fill .env
docker compose up --build
docker compose exec web python manage.py migrate --database=auth
docker compose exec web python manage.py migrate --database=default
docker compose exec web python manage.py seed_platform
docker compose exec web python manage.py warm_databases
```

Production (Nginx + TLS):

```bash
mkdir -p deploy/certs
# fullchain.pem va privkey.pem joylashtiring
docker compose -f docker-compose.yml -f docker-compose.production.yml up -d --build
```

Nginx konfiguratsiyasi: `deploy/nginx.conf`. TLS sertifikatlar hech qachon commit qilinmaydi.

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
- Google OAuth Client credentiallari berilmagan → Google login productionda blocker.
- Judge0 URL/key berilmagan → production code execution blocker; lokalda ishlaydi.
- App lokal, database’lar esa AQSh (TiDB) va Yevropa (Neon) regionida. Har bir warm SQL so‘rovi ~170–500 ms oladi; Neon uzoq idle bo‘lsa cold start 30+ soniya bo‘lishi mumkin. Hozir `cached_db` sessiyalar, 30 daqiqalik user/profile cache, public sahifalar uchun 1 soatlik cache va 40 daqiqalik background refresh ishlaydi. Eng tez lokal tajriba uchun ikkala URLni lokal PostgreSQL’ga qarating yoki ilovani database’lar yaqinida hosting qiling.
- Barcha kurs, modul, dars, test savoli/javobi, coding vazifasi, o‘yin, FAQ, rank va achievement kontenti ingliz va rus tillariga `translate_content` orqali tarjima qilingan va `TranslationEntry` jadvalida saqlanadi. Yangi admin kontenti qo‘shilganda buyruq qayta ishga tushirilishi kerak.
- UI qobig‘i va email shablonlari (navigatsiya, sahifa sarlavhalari, tugmalar, auth, dashboard, chat, games, leaderboard, 503, tasdiqlash/parol tiklash xatlari) o‘zbek, ingliz va rus tillarida tarjima qilingan. Chat xabarlari, foydalanuvchi savol-javoblari va username kabi user-generated matnlar tarjima qilinmaydi. Ilova ichidagi bildirishnomalar yaratilgan paytdagi faol tilni saqlaydi; eski bildirishnomalar keyin avtomatik qayta tarjima qilinmaydi. Mashina tarjimalarini native speaker ko‘rib chiqishi tavsiya etiladi.
- Lokal code runner Windows’da OS-level network/filesystem sandbox emas. Production uchun Judge0 majburiy.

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

## 17. Litsenziya / egalik

Virus-Coding nomi, logotipi va ushbu loyiha fayllari foydalanuvchining loyihasi doirasida taqdim etiladi.

## 18. Muallif / sayt egasi

- **VirusDev** — [virusdev.uz](https://virusdev.uz/)
- Email: [virusdev.uz@gmail.com](mailto:virusdev.uz@gmail.com)
- GitHub: [github.com/virusdevuz](https://github.com/virusdevuz)
- Telefon: [+998 (50) 716-47-41](tel:+998507164741)
