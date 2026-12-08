"""Deterministic builders for quiz content and coding tasks."""
from __future__ import annotations

import hashlib
import random
import sqlite3
import uuid
from textwrap import dedent


def _rng(key: str) -> random.Random:
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return random.Random(int(digest[:16], 16))


def _unique_options(correct: str, pool: list[str], key: str) -> list[str]:
    options = []
    seen = {correct.strip().casefold()}
    for item in pool:
        value = str(item).strip()
        if not value or value.casefold() in seen:
            continue
        options.append(value)
        seen.add(value.casefold())
        if len(options) == 3:
            break
    fallback = [
        "Hech qanday tekshiruvsiz natijani taxmin qilish",
        "Xatolarni foydalanuvchidan yashirish",
        "Barcha ma’lumotlarni validatsiyasiz qabul qilish",
        "Faqat frontendda himoyani ta’minlash",
        "Konfiguratsiyani source code ichida saqlash",
    ]
    for item in fallback:
        if len(options) >= 3:
            break
        if item.casefold() not in seen:
            options.append(item)
            seen.add(item.casefold())
    result = [correct, *options[:3]]
    _rng(key).shuffle(result)
    return result


def build_quiz_payload(lesson, siblings) -> list[dict]:
    """Build five original questions from authored lesson content."""
    others = [item for item in siblings if item.title != lesson.title]
    titles = [item.title for item in others]
    mistakes = [item.mistake for item in others]
    points = [point for item in others for point in item.points]
    tools = [tool for item in others for tool in item.tools]
    common_mistakes = [
        "Faqat happy path ni sinash",
        "Validatsiyani butunlay frontendga topshirish",
        "Maxfiy kalitlarni repoga joylash",
        "Xatoliklarni log qilmaslik",
    ]

    questions = []
    specs = [
        (
            f"Quyidagi tavsif qaysi dars mavzusiga tegishli? “{lesson.summary}”",
            lesson.title,
            titles,
            lesson.summary,
        ),
        (
            f"“{lesson.title}” mavzusida qaysi yondashuv to‘g‘ri hisoblanadi?",
            lesson.points[0],
            mistakes + common_mistakes,
            f"To‘g‘ri yondashuv: {lesson.points[0]}",
        ),
        (
            f"Qaysi holat “{lesson.title}” bo‘yicha keng tarqalgan xato hisoblanadi?",
            lesson.mistake,
            points + [lesson.points[1]],
            f"Bu xatoning oldini olish muhim: {lesson.mistake}",
        ),
        (
            f"Ushbu kod misoli asosan qaysi dars doirasida ko‘rsatiladi?\n\n```\n{lesson.code}\n```",
            lesson.title,
            titles,
            f"Kod “{lesson.title}” darsining amaliy misoli hisoblanadi.",
        ),
        (
            f"“{lesson.title}” mavzusi bo‘yicha qaysi vositadan foydalanish bevosita mos?",
            lesson.tools[0],
            tools,
            f"{lesson.tools[0]} ushbu mavzu amaliyotida ishlatiladi.",
        ),
    ]
    for idx, (text, correct, pool, explanation) in enumerate(specs, start=1):
        options = _unique_options(correct, pool, f"{lesson.title}:{idx}")
        questions.append(
            {
                "text": text,
                "explanation": explanation,
                "order": idx,
                "answers": [
                    {"text": option, "is_correct": option == correct, "order": answer_order}
                    for answer_order, option in enumerate(options, start=1)
                ],
            }
        )
    return questions


def _detect_language(code: str, default: str) -> str:
    stripped = code.strip()
    lowered = stripped.lower()
    if stripped.startswith("<"):
        return "html"
    if any(lowered.startswith(token) for token in ("curl ", "dig ", "git ", "python ", "npm ", "next ", "mkdir")) or "\\n" in stripped and "powershell" in lowered:
        return "bash"
    if any(keyword in lowered for keyword in ("select ", "create table", "show ", "begin;", "explain ")):
        return "sql"
    if any(lowered.startswith(token) for token in ("def ", "import ", "from ", "class ")):
        return "python"
    if "{" in stripped and ":" in stripped and ";" in stripped and not any(
        token in stripped for token in ("=>", "const ", "let ", "console.log")
    ):
        return "css"
    return default


def render_lesson_markdown(course, lesson) -> str:
    language = _detect_language(lesson.code, course.language)
    points = "\n".join(f"- {point}" for point in lesson.points)
    return (
        f"## {lesson.title}\n\n"
        f"{lesson.summary}\n\n"
        "### Asosiy g‘oyalar\n\n"
        f"{points}\n\n"
        "### Kod misoli\n\n"
        f"```{language}\n{lesson.code}\n```\n\n"
        "### Amaliy qo‘llash\n\n"
        "Ushbu mavzuni o‘zlashtirish uchun quyidagi qadamlarni bajaring:\n\n"
        "1. Kod misolini o‘z muhitingizda ishga tushiring va natijani kuzating.\n"
        "2. Kamida bitta kirish qiymatini o‘zgartirib, xatti-harakatni solishtiring.\n"
        f"3. Quyidagi vaziyatda yechimni qo‘llang: {lesson.points[1].lower()}.\n"
        "4. Natijani test yoki devtools bilan tekshiring va xulosa yozing.\n\n"
        "### Diqqat qiling\n\n"
        f"> Keng tarqalgan xato: **{lesson.mistake}**. Bu holat mavzuning asosiy tamoyilini buzadi va keyingi bosqichlarda qiyinchilik tug‘diradi.\n\n"
        "### Mustahkamlash\n\n"
        f"- “{lesson.points[0]}” tamoyilini bir jumlada tushuntirib bering.\n"
        f"- “{lesson.points[2]}” bo‘yicha kichik sinov yozing.\n"
        f"- Natijani “{lesson.tools[0]}” yordamida tekshiring."
    )


def _py_tests(easy_offset: int, divisor: int, prime_cases: tuple[int, int, int]) -> dict:
    easy_inputs = ["3", "7", "-2"]
    easy_expected = [str(int(value) * 2 + easy_offset) for value in easy_inputs]
    medium_inputs = ["10", "25", "3"]
    medium_expected = [str(sum(range(divisor, int(value) + 1, divisor))) for value in medium_inputs]
    prime_cases_values = list(prime_cases)

    def prime_count(limit: int) -> int:
        if limit < 2:
            return 0
        sieve = [True] * (limit + 1)
        sieve[0] = sieve[1] = False
        for candidate in range(2, int(limit ** 0.5) + 1):
            if sieve[candidate]:
                for multiple in range(candidate * candidate, limit + 1, candidate):
                    sieve[multiple] = False
        return sum(sieve)

    hard_expected = [str(prime_count(value)) for value in prime_cases_values]
    return {
        "easy": list(zip(easy_inputs, easy_expected)),
        "medium": list(zip(medium_inputs, medium_expected)),
        "hard": list(zip([str(v) for v in prime_cases_values], hard_expected)),
    }


def _python_task_payload(lesson, course, lesson_index: int) -> list[dict]:
    easy_offset = (lesson_index + course.order) % 9 + 1
    divisor = lesson_index % 4 + 2
    prime_cases = (10 + lesson_index, 30 + lesson_index, 1)
    tests = _py_tests(easy_offset, divisor, prime_cases)
    prefix = f"{lesson.title} mavzusini mustahkamlash"
    tasks = [
        {
            "slug": "easy",
            "title": f"Easy — {lesson.title}: qiymatni hisoblash",
            "description": (
                f"**{prefix}.**\n\nKiritishda bitta butun son `n` beriladi. "
                f"`n` ni ikkiga ko‘paytirib, natijaga `{easy_offset}` qo‘shing va ekranga chiqaring.\n\n"
                "**Kirish:** bitta butun son  \n**Chiqish:** bitta butun son"
            ),
            "difficulty": "easy",
            "starter_code": "n = int(input())\n\n# TODO: natijani hisoblang\nresult = 0\nprint(result)\n",
            "solution_code": f"n = int(input())\nprint(n * 2 + {easy_offset})\n",
            "hints": ["Avval n ni o‘qing, keyin arifmetik amalni bajaring.", f"Formula: n * 2 + {easy_offset}."],
            "xp_reward": 50,
            "tests": tests["easy"],
            "language": "python",
        },
        {
            "slug": "medium",
            "title": f"Medium — {lesson.title}: bo‘linuvchilar yig‘indisi",
            "description": (
                f"**{prefix}.**\n\nKiritishda bitta butun son `n` beriladi. "
                f"1 dan `n` gacha bo‘lgan sonlardan `{divisor}` ga bo‘linadiganlarining yig‘indisini toping.\n\n"
                "**Kirish:** bitta butun son  \n**Chiqish:** yig‘indi"
            ),
            "difficulty": "medium",
            "starter_code": "n = int(input())\n\n# TODO: yig‘indini hisoblang\ntotal = 0\nprint(total)\n",
            "solution_code": f"n = int(input())\nprint(sum(range({divisor}, n + 1, {divisor})))\n",
            "hints": [f"{divisor} qadam bilan range ishlatishingiz mumkin.", "Yig‘indi uchun sum() dan foydalaning."],
            "xp_reward": 100,
            "tests": tests["medium"],
            "language": "python",
        },
        {
            "slug": "hard",
            "title": f"Hard — {lesson.title}: tub sonlar soni",
            "description": (
                f"**{prefix}.**\n\nKiritishda bitta butun son `n` beriladi. "
                "1 dan n gacha (n kiritilgan) bo‘lgan tub sonlar sonini toping. "
                "Yechimni samarali qilib yozing.\n\n"
                "**Kirish:** bitta butun son  \n**Chiqish:** tub sonlar soni"
            ),
            "difficulty": "hard",
            "starter_code": "n = int(input())\n\n# TODO: tub sonlarni sanang\ncount = 0\nprint(count)\n",
            "solution_code": (
                "n = int(input())\n"
                "if n < 2:\n"
                "    print(0)\n"
                "else:\n"
                "    sieve = [True] * (n + 1)\n"
                "    sieve[0] = sieve[1] = False\n"
                "    for i in range(2, int(n ** 0.5) + 1):\n"
                "        if sieve[i]:\n"
                "            for j in range(i * i, n + 1, i):\n"
                "                sieve[j] = False\n"
                "    print(sum(sieve))\n"
            ),
            "hints": ["Eratosthenes elagi O(n log log n) vaqtda ishlaydi.", "0 va 1 tub son emas."],
            "xp_reward": 200,
            "tests": tests["hard"],
            "language": "python",
        },
    ]
    return tasks


def _javascript_task_payload(lesson, course, lesson_index: int) -> list[dict]:
    easy_offset = (lesson_index + course.order) % 9 + 2
    divisor = lesson_index % 4 + 3
    prime_cases = (10 + lesson_index, 25 + lesson_index, 2)
    tests = _py_tests(easy_offset, divisor, prime_cases)
    prefix = f"{lesson.title} mavzusi bo‘yicha amaliy mashq"
    tasks = [
        {
            "slug": "easy",
            "title": f"Easy — {lesson.title}: arifmetik transformatsiya",
            "description": (
                f"**{prefix}.**\n\nKiritishda bitta butun son `n` beriladi. "
                f"Natijani `n * 2 + {easy_offset}` formula bo‘yicha hisoblab chiqaring.\n\n"
                "**Kirish:** bitta butun son  \n**Chiqish:** bitta butun son"
            ),
            "difficulty": "easy",
            "starter_code": "const fs = require('fs');\nconst n = Number(fs.readFileSync(0, 'utf8').trim());\n// TODO: natijani hisoblang\nconst result = 0;\nconsole.log(result);\n",
            "solution_code": f"const fs = require('fs');\nconst n = Number(fs.readFileSync(0, 'utf8').trim());\nconsole.log(n * 2 + {easy_offset});\n",
            "hints": ["stdin ni Number ga aylantirishni unutmang.", f"Formula: n * 2 + {easy_offset}."],
            "xp_reward": 50,
            "tests": tests["easy"],
            "language": "javascript",
        },
        {
            "slug": "medium",
            "title": f"Medium — {lesson.title}: karralilar yig‘indisi",
            "description": (
                f"**{prefix}.**\n\nKiritishda bitta butun son `n` beriladi. "
                f"1 dan n gacha `{divisor}` ga bo‘linadigan sonlar yig‘indisini toping.\n\n"
                "**Kirish:** bitta butun son  \n**Chiqish:** yig‘indi"
            ),
            "difficulty": "medium",
            "starter_code": "const fs = require('fs');\nconst n = Number(fs.readFileSync(0, 'utf8').trim());\nlet total = 0;\n// TODO: yig‘indini hisoblang\nconsole.log(total);\n",
            "solution_code": (
                "const fs = require('fs');\n"
                "const n = Number(fs.readFileSync(0, 'utf8').trim());\n"
                "let total = 0;\n"
                f"for (let value = {divisor}; value <= n; value += {divisor}) total += value;\n"
                "console.log(total);\n"
            ),
            "hints": [f"for siklni {divisor} qadam bilan yozing.", "Yig‘indini 0 dan boshlang."],
            "xp_reward": 100,
            "tests": tests["medium"],
            "language": "javascript",
        },
        {
            "slug": "hard",
            "title": f"Hard — {lesson.title}: tub sonlar algoritmi",
            "description": (
                f"**{prefix}.**\n\nKiritishda bitta butun son `n` beriladi. "
                "1 dan n gacha bo‘lgan tub sonlar sonini hisoblang. "
                "Eratosthenes elagidan foydalaning.\n\n"
                "**Kirish:** bitta butun son  \n**Chiqish:** tub sonlar soni"
            ),
            "difficulty": "hard",
            "starter_code": "const fs = require('fs');\nconst n = Number(fs.readFileSync(0, 'utf8').trim());\n// TODO: tub sonlarni sanang\nlet count = 0;\nconsole.log(count);\n",
            "solution_code": (
                "const fs = require('fs');\n"
                "const n = Number(fs.readFileSync(0, 'utf8').trim());\n"
                "if (n < 2) { console.log(0); }\n"
                "else {\n"
                "  const sieve = new Array(n + 1).fill(true);\n"
                "  sieve[0] = sieve[1] = false;\n"
                "  for (let i = 2; i * i <= n; i++) {\n"
                "    if (!sieve[i]) continue;\n"
                "    for (let j = i * i; j <= n; j += i) sieve[j] = false;\n"
                "  }\n"
                "  console.log(sieve.filter(Boolean).length);\n"
                "}\n"
            ),
            "hints": ["Elak massivi n + 1 uzunlikda bo‘ladi.", "i * i <= n sharti yordamida optimallashtiring."],
            "xp_reward": 200,
            "tests": tests["hard"],
            "language": "javascript",
        },
    ]
    return tasks


def _sql_fixture(seed: int, variant: int) -> str:
    tracks = ["Frontend", "Backend", "FullStack"]
    names = ["ali", "laylo", "sardor", "madinа", "jasur", "nodira", "bekzod", "shahnoza"]
    rows = []
    for index, name in enumerate(names):
        xp = 40 + ((seed * 17 + variant * 23 + index * 37) % 180)
        track = tracks[(seed + variant + index) % 3]
        rows.append(f"({index + 1}, '{name}{variant}{index}', {xp}, '{track}')")
    project_rows = []
    project_id = 1
    for learner_id in range(1, 9):
        for project_index in range(1, 3):
            score = 50 + ((seed * 11 + variant * 13 + learner_id * 7 + project_index * 19) % 60)
            title = f"Loyiha-{project_index}-{learner_id}"
            project_rows.append(f"({project_id}, {learner_id}, '{title}', {score})")
            project_id += 1
    return (
        "CREATE TABLE learners (id INTEGER PRIMARY KEY, username TEXT NOT NULL, xp INTEGER NOT NULL, track TEXT NOT NULL);\n"
        "CREATE TABLE projects (id INTEGER PRIMARY KEY, learner_id INTEGER NOT NULL, title TEXT NOT NULL, score INTEGER NOT NULL);\n"
        f"INSERT INTO learners (id, username, xp, track) VALUES {', '.join(rows)};\n"
        f"INSERT INTO projects (id, learner_id, title, score) VALUES {', '.join(project_rows)};\n"
    )


def _sql_expected(fixture: str, query: str) -> str:
    connection = sqlite3.connect(":memory:")
    try:
        connection.executescript(fixture)
        cursor = connection.execute(query)
        rows = cursor.fetchall()
        return "\n".join("|".join("NULL" if value is None else str(value) for value in row) for row in rows)
    finally:
        connection.close()


def _sql_task_payload(lesson, course, lesson_index: int) -> list[dict]:
    seed = (course.order or 1) * 13 + lesson_index * 7
    threshold = 90 + (seed % 40)
    project_threshold = 85 + (seed % 10)
    fixtures = [_sql_fixture(seed, variant) for variant in range(3)]
    easy_query = f"SELECT username FROM learners WHERE xp >= {threshold} ORDER BY username;"
    medium_query = "SELECT track, SUM(xp) AS total_xp FROM learners GROUP BY track ORDER BY total_xp DESC, track;"
    hard_query = (
        "SELECT l.username, p.title FROM learners l "
        "JOIN projects p ON p.learner_id = l.id "
        f"WHERE p.score >= {project_threshold} ORDER BY l.username, p.title;"
    )
    common = (
        "### Mavjud jadvallar\n\n"
        "`learners(id, username, xp, track)` va `projects(id, learner_id, title, score)`.\n\n"
        "Faqat bitta `SELECT` so‘rovini yozing. Natija satrlari `|` bilan ajratilgan holda solishtiriladi."
    )
    tasks = [
        {
            "slug": "easy",
            "title": f"Easy — {lesson.title}: WHERE bilan filtrlash",
            "description": f"XP qiymati `{threshold}` dan katta yoki unga teng learnerlarning username larini alifbo tartibida chiqaring.\n\n{common}",
            "difficulty": "easy",
            "starter_code": "-- Faqat SELECT so‘rovi\nSELECT username FROM learners WHERE ... ORDER BY username;\n",
            "solution_code": easy_query,
            "hints": ["WHERE xp >= ... shartini ishlating.", "ORDER BY username natijani tartiblaydi."],
            "xp_reward": 50,
            "tests": [(_sql_expected(f, easy_query), f) for f in fixtures],
            "language": "sql",
            "fixture_sql": fixtures[0],
        },
        {
            "slug": "medium",
            "title": f"Medium — {lesson.title}: GROUP BY hisoboti",
            "description": f"Har bir track bo‘yicha XP yig‘indisini `total_xp` ustunida chiqaring va kamayish tartibida, teng bo‘lsa track nomi bo‘yicha tartiblang.\n\n{common}",
            "difficulty": "medium",
            "starter_code": "-- Faqat SELECT so‘rovi\nSELECT track, SUM(xp) AS total_xp FROM learners GROUP BY track ORDER BY ...;\n",
            "solution_code": medium_query,
            "hints": ["GROUP BY track ishlatiladi.", "ORDER BY total_xp DESC, track."],
            "xp_reward": 100,
            "tests": [(_sql_expected(f, medium_query), f) for f in fixtures],
            "language": "sql",
            "fixture_sql": fixtures[0],
        },
        {
            "slug": "hard",
            "title": f"Hard — {lesson.title}: JOIN va shartli tanlov",
            "description": f"Score qiymati `{project_threshold}` dan katta yoki teng bo‘lgan loyihalar uchun learner username va loyiha nomini chiqaring. Avval username, keyin loyiha nomi bo‘yicha tartiblang.\n\n{common}",
            "difficulty": "hard",
            "starter_code": "-- Faqat SELECT so‘rovi\nSELECT l.username, p.title\nFROM learners l\nJOIN projects p ON ...\nWHERE ...\nORDER BY ...;\n",
            "solution_code": hard_query,
            "hints": ["JOIN shartini learner_id va id orqali yozing.", "WHERE p.score >= ... va ORDER BY l.username, p.title."],
            "xp_reward": 200,
            "tests": [(_sql_expected(f, hard_query), f) for f in fixtures],
            "language": "sql",
            "fixture_sql": fixtures[0],
        },
    ]
    return tasks


def build_task_payloads(course, lesson, lesson_index: int) -> list[dict]:
    if course.language == "sql":
        return _sql_task_payload(lesson, course, lesson_index)
    if course.language == "javascript":
        return _javascript_task_payload(lesson, course, lesson_index)
    return _python_task_payload(lesson, course, lesson_index)
