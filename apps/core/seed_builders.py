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


_QUIZ_FALLBACK_OPTIONS = {
    "uz": [
        "Hech qanday tekshiruvsiz natijani taxmin qilish",
        "Xatolarni foydalanuvchidan yashirish",
        "Barcha ma’lumotlarni validatsiyasiz qabul qilish",
        "Faqat frontendda himoyani ta’minlash",
        "Konfiguratsiyani source code ichida saqlash",
    ],
    "en": [
        "Guessing the result without any verification",
        "Hiding errors from the user",
        "Accepting all data without validation",
        "Providing protection only on the frontend",
        "Storing configuration inside source code",
    ],
    "ru": [
        "Угадывать результат без какой-либо проверки",
        "Скрывать ошибки от пользователя",
        "Принимать все данные без валидации",
        "Обеспечивать защиту только на frontend",
        "Хранить конфигурацию внутри исходного кода",
    ],
}

_QUIZ_COMMON_MISTAKES = {
    "uz": [
        "Faqat happy path ni sinash",
        "Validatsiyani butunlay frontendga topshirish",
        "Maxfiy kalitlarni repoga joylash",
        "Xatoliklarni log qilmaslik",
    ],
    "en": [
        "Testing only the happy path",
        "Leaving all validation to the frontend",
        "Committing secret keys to the repository",
        "Failing to log errors",
    ],
    "ru": [
        "Тестировать только успешный сценарий",
        "Передавать всю валидацию на фронтенд",
        "Хранить секретные ключи в репозитории",
        "Не логировать ошибки",
    ],
}

_QUIZ_TEXT = {
    "uz": {
        "q1": "Quyidagi tavsif qaysi dars mavzusiga tegishli? “{summary}”",
        "q2": "“{title}” mavzusida qaysi yondashuv to‘g‘ri hisoblanadi?",
        "q2_exp": "To‘g‘ri yondashuv: {point}",
        "q3": "Qaysi holat “{title}” bo‘yicha keng tarqalgan xato hisoblanadi?",
        "q3_exp": "Bu xatoning oldini olish muhim: {mistake}",
        "q4": "Ushbu kod misoli asosan qaysi dars doirasida ko‘rsatiladi?\n\n```\n{code}\n```",
        "q4_exp": "Kod “{title}” darsining amaliy misoli hisoblanadi.",
        "q5": "“{title}” mavzusi bo‘yicha qaysi vositadan foydalanish bevosita mos?",
        "q5_exp": "{tool} ushbu mavzu amaliyotida ishlatiladi.",
    },
    "en": {
        "q1": "Which lesson topic does this description belong to? “{summary}”",
        "q2": "Which approach is correct for the “{title}” topic?",
        "q2_exp": "Correct approach: {point}",
        "q3": "Which situation is a common mistake in “{title}”?",
        "q3_exp": "It is important to avoid this mistake: {mistake}",
        "q4": "Which lesson is this code example primarily part of?\n\n```\n{code}\n```",
        "q4_exp": "The code is a practical example from the “{title}” lesson.",
        "q5": "Which tool is directly appropriate for the “{title}” topic?",
        "q5_exp": "{tool} is used in practice for this topic.",
    },
    "ru": {
        "q1": "К какой теме урока относится это описание? «{summary}»",
        "q2": "Какой подход является правильным для темы «{title}»?",
        "q2_exp": "Правильный подход: {point}",
        "q3": "Какая ситуация является распространённой ошибкой в теме «{title}»?",
        "q3_exp": "Важно избегать этой ошибки: {mistake}",
        "q4": "К какому уроку относится этот пример кода?\n\n```\n{code}\n```",
        "q4_exp": "Код является практическим примером урока «{title}».",
        "q5": "Какой инструмент напрямую подходит для темы «{title}»?",
        "q5_exp": "{tool} используется на практике в этой теме.",
    },
}


def _unique_options(correct: str, pool: list[str], key: str, lang: str = "uz") -> list[str]:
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
    fallback = _QUIZ_FALLBACK_OPTIONS.get(lang, _QUIZ_FALLBACK_OPTIONS["uz"])
    for item in fallback:
        if len(options) >= 3:
            break
        if item.casefold() not in seen:
            options.append(item)
            seen.add(item.casefold())
    result = [correct, *options[:3]]
    _rng(key).shuffle(result)
    return result


def build_quiz_payload(lesson, siblings, lang: str = "uz", shuffle_key: str | None = None) -> list[dict]:
    """Build five original questions from authored lesson content."""
    text = _QUIZ_TEXT.get(lang, _QUIZ_TEXT["uz"])
    others = [item for item in siblings if item.title != lesson.title]
    titles = [item.title for item in others]
    mistakes = [item.mistake for item in others]
    points = [point for item in others for point in item.points]
    tools = [tool for item in others for tool in item.tools]
    common_mistakes = _QUIZ_COMMON_MISTAKES.get(lang, _QUIZ_COMMON_MISTAKES["uz"])
    option_seed = shuffle_key or lesson.title

    questions = []
    specs = [
        (
            text["q1"].format(summary=lesson.summary),
            lesson.title,
            titles,
            lesson.summary,
        ),
        (
            text["q2"].format(title=lesson.title),
            lesson.points[0],
            mistakes + common_mistakes,
            text["q2_exp"].format(point=lesson.points[0]),
        ),
        (
            text["q3"].format(title=lesson.title),
            lesson.mistake,
            points + [lesson.points[1]],
            text["q3_exp"].format(mistake=lesson.mistake),
        ),
        (
            text["q4"].format(code=lesson.code),
            lesson.title,
            titles,
            text["q4_exp"].format(title=lesson.title),
        ),
        (
            text["q5"].format(title=lesson.title),
            lesson.tools[0],
            tools,
            text["q5_exp"].format(tool=lesson.tools[0]),
        ),
    ]
    for idx, (question_text, correct, pool, explanation) in enumerate(specs, start=1):
        options = _unique_options(correct, pool, f"{option_seed}:{idx}", lang)
        questions.append(
            {
                "text": question_text,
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


def render_lesson_markdown(course, lesson, lang: str = "uz") -> str:
    language = _detect_language(lesson.code, course.language)
    points = "\n".join(f"- {point}" for point in lesson.points)
    if lang == "en":
        return (
            f"## {lesson.title}\n\n"
            f"{lesson.summary}\n\n"
            "### Key ideas\n\n"
            f"{points}\n\n"
            "### Code example\n\n"
            f"```{language}\n{lesson.code}\n```\n\n"
            "### Practical application\n\n"
            "To master this topic, complete the following steps:\n\n"
            "1. Run the code example in your environment and observe the result.\n"
            "2. Change at least one input value and compare the behavior.\n"
            f"3. Apply the solution in the following situation: {lesson.points[1].lower()}.\n"
            "4. Verify the result with tests or DevTools and write down your conclusion.\n\n"
            "### Watch out\n\n"
            f"> Common mistake: **{lesson.mistake}**. This breaks the core principle of the topic and causes difficulties in later steps.\n\n"
            "### Reinforcement\n\n"
            f"- Explain the principle “{lesson.points[0]}” in one sentence.\n"
            f"- Write a small test for “{lesson.points[2]}”.\n"
            f"- Verify the result using “{lesson.tools[0]}”."
        )
    if lang == "ru":
        return (
            f"## {lesson.title}\n\n"
            f"{lesson.summary}\n\n"
            "### Ключевые идеи\n\n"
            f"{points}\n\n"
            "### Пример кода\n\n"
            f"```{language}\n{lesson.code}\n```\n\n"
            "### Практическое применение\n\n"
            "Чтобы освоить тему, выполните следующие шаги:\n\n"
            "1. Запустите пример кода в своём окружении и понаблюдайте за результатом.\n"
            "2. Измените хотя бы одно входное значение и сравните поведение.\n"
            f"3. Примените решение в следующей ситуации: {lesson.points[1].lower()}.\n"
            "4. Проверьте результат с помощью тестов или DevTools и запишите вывод.\n\n"
            "### Обратите внимание\n\n"
            f"> Частая ошибка: **{lesson.mistake}**. Это нарушает основной принцип темы и создаёт трудности на следующих шагах.\n\n"
            "### Закрепление\n\n"
            f"- Объясните принцип «{lesson.points[0]}» одним предложением.\n"
            f"- Напишите небольшой тест для «{lesson.points[2]}».\n"
            f"- Проверьте результат с помощью «{lesson.tools[0]}»."
        )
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


def _python_task_payload(lesson, course, lesson_index: int, lang: str = "uz") -> list[dict]:
    easy_offset = (lesson_index + course.order) % 9 + 1
    divisor = lesson_index % 4 + 2
    prime_cases = (10 + lesson_index, 30 + lesson_index, 1)
    tests = _py_tests(easy_offset, divisor, prime_cases)
    if lang == "en":
        easy_title = f"Easy — {lesson.title}: calculate a value"
        easy_description = (
            f"**Practice for the “{lesson.title}” topic.**\n\nA single integer `n` is given. "
            f"Multiply `n` by 2, add `{easy_offset}`, and print the result.\n\n"
            "**Input:** one integer  \n**Output:** one integer"
        )
        easy_hints = ["First read n, then perform the arithmetic operation.", f"Formula: n * 2 + {easy_offset}."]
        medium_title = f"Medium — {lesson.title}: sum of multiples"
        medium_description = (
            f"**Practice for the “{lesson.title}” topic.**\n\nA single integer `n` is given. "
            f"Find the sum of numbers from 1 to `n` that are divisible by `{divisor}`.\n\n"
            "**Input:** one integer  \n**Output:** sum"
        )
        medium_hints = [f"You can use range with step {divisor}.", "Use sum() to calculate the total."]
        hard_title = f"Hard — {lesson.title}: count primes"
        hard_description = (
            f"**Practice for the “{lesson.title}” topic.**\n\nA single integer `n` is given. "
            "Count the number of primes from 1 to n (inclusive). "
            "Write an efficient solution.\n\n"
            "**Input:** one integer  \n**Output:** number of primes"
        )
        hard_hints = ["The sieve of Eratosthenes runs in O(n log log n).", "0 and 1 are not prime numbers."]
    elif lang == "ru":
        easy_title = f"Easy — {lesson.title}: вычисление значения"
        easy_description = (
            f"**Практика по теме «{lesson.title}».**\n\nНа вход подаётся одно целое число `n`. "
            f"Умножьте `n` на 2, прибавьте `{easy_offset}` и выведите результат.\n\n"
            "**Вход:** одно целое число  \n**Выход:** одно целое число"
        )
        easy_hints = ["Сначала прочитайте n, затем выполните арифметическую операцию.", f"Формула: n * 2 + {easy_offset}."]
        medium_title = f"Medium — {lesson.title}: сумма кратных"
        medium_description = (
            f"**Практика по теме «{lesson.title}».**\n\nНа вход подаётся одно целое число `n`. "
            f"Найдите сумму чисел от 1 до `n`, делящихся на `{divisor}`.\n\n"
            "**Вход:** одно целое число  \n**Выход:** сумма"
        )
        medium_hints = [f"Можно использовать range с шагом {divisor}.", "Для суммы используйте sum()."]
        hard_title = f"Hard — {lesson.title}: количество простых чисел"
        hard_description = (
            f"**Практика по теме «{lesson.title}».**\n\nНа вход подаётся одно целое число `n`. "
            "Найдите количество простых чисел от 1 до n (включительно). "
            "Напишите эффективное решение.\n\n"
            "**Вход:** одно целое число  \n**Выход:** количество простых чисел"
        )
        hard_hints = ["Решето Эратосфена работает за O(n log log n).", "0 и 1 не являются простыми числами."]
    else:
        prefix = f"{lesson.title} mavzusini mustahkamlash"
        easy_title = f"Easy — {lesson.title}: qiymatni hisoblash"
        easy_description = (
            f"**{prefix}.**\n\nKiritishda bitta butun son `n` beriladi. "
            f"`n` ni ikkiga ko‘paytirib, natijaga `{easy_offset}` qo‘shing va ekranga chiqaring.\n\n"
            "**Kirish:** bitta butun son  \n**Chiqish:** bitta butun son"
        )
        easy_hints = ["Avval n ni o‘qing, keyin arifmetik amalni bajaring.", f"Formula: n * 2 + {easy_offset}."]
        medium_title = f"Medium — {lesson.title}: bo‘linuvchilar yig‘indisi"
        medium_description = (
            f"**{prefix}.**\n\nKiritishda bitta butun son `n` beriladi. "
            f"1 dan `n` gacha bo‘lgan sonlardan `{divisor}` ga bo‘linadiganlarining yig‘indisini toping.\n\n"
            "**Kirish:** bitta butun son  \n**Chiqish:** yig‘indi"
        )
        medium_hints = [f"{divisor} qadam bilan range ishlatishingiz mumkin.", "Yig‘indi uchun sum() dan foydalaning."]
        hard_title = f"Hard — {lesson.title}: tub sonlar soni"
        hard_description = (
            f"**{prefix}.**\n\nKiritishda bitta butun son `n` beriladi. "
            "1 dan n gacha (n kiritilgan) bo‘lgan tub sonlar sonini toping. "
            "Yechimni samarali qilib yozing.\n\n"
            "**Kirish:** bitta butun son  \n**Chiqish:** tub sonlar soni"
        )
        hard_hints = ["Eratosthenes elagi O(n log log n) vaqtda ishlaydi.", "0 va 1 tub son emas."]
    tasks = [
        {
            "slug": "easy",
            "title": easy_title,
            "description": easy_description,
            "difficulty": "easy",
            "starter_code": "n = int(input())\n\n# TODO: natijani hisoblang\nresult = 0\nprint(result)\n",
            "solution_code": f"n = int(input())\nprint(n * 2 + {easy_offset})\n",
            "hints": easy_hints,
            "xp_reward": 50,
            "tests": tests["easy"],
            "language": "python",
        },
        {
            "slug": "medium",
            "title": medium_title,
            "description": medium_description,
            "difficulty": "medium",
            "starter_code": "n = int(input())\n\n# TODO: yig‘indini hisoblang\ntotal = 0\nprint(total)\n",
            "solution_code": f"n = int(input())\nprint(sum(range({divisor}, n + 1, {divisor})))\n",
            "hints": medium_hints,
            "xp_reward": 100,
            "tests": tests["medium"],
            "language": "python",
        },
        {
            "slug": "hard",
            "title": hard_title,
            "description": hard_description,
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
            "hints": hard_hints,
            "xp_reward": 200,
            "tests": tests["hard"],
            "language": "python",
        },
    ]
    return tasks


def _javascript_task_payload(lesson, course, lesson_index: int, lang: str = "uz") -> list[dict]:
    easy_offset = (lesson_index + course.order) % 9 + 2
    divisor = lesson_index % 4 + 3
    prime_cases = (10 + lesson_index, 25 + lesson_index, 2)
    tests = _py_tests(easy_offset, divisor, prime_cases)
    if lang == "en":
        easy_title = f"Easy — {lesson.title}: arithmetic transformation"
        easy_description = (
            f"**Practice for the “{lesson.title}” topic.**\n\nA single integer `n` is given. "
            f"Compute and print the result using the formula `n * 2 + {easy_offset}`.\n\n"
            "**Input:** one integer  \n**Output:** one integer"
        )
        easy_hints = ["Remember to convert stdin with Number.", f"Formula: n * 2 + {easy_offset}."]
        medium_title = f"Medium — {lesson.title}: sum of multiples"
        medium_description = (
            f"**Practice for the “{lesson.title}” topic.**\n\nA single integer `n` is given. "
            f"Find the sum of numbers from 1 to n that are divisible by `{divisor}`.\n\n"
            "**Input:** one integer  \n**Output:** sum"
        )
        medium_hints = [f"Write a for loop with step {divisor}.", "Start the sum at 0."]
        hard_title = f"Hard — {lesson.title}: prime counting algorithm"
        hard_description = (
            f"**Practice for the “{lesson.title}” topic.**\n\nA single integer `n` is given. "
            "Count the number of primes from 1 to n. "
            "Use the sieve of Eratosthenes.\n\n"
            "**Input:** one integer  \n**Output:** number of primes"
        )
        hard_hints = ["The sieve array has length n + 1.", "Optimize using the condition i * i <= n."]
    elif lang == "ru":
        easy_title = f"Easy — {lesson.title}: арифметическое преобразование"
        easy_description = (
            f"**Практика по теме «{lesson.title}».**\n\nНа вход подаётся одно целое число `n`. "
            f"Вычислите и выведите результат по формуле `n * 2 + {easy_offset}`.\n\n"
            "**Вход:** одно целое число  \n**Выход:** одно целое число"
        )
        easy_hints = ["Не забудьте преобразовать stdin через Number.", f"Формула: n * 2 + {easy_offset}."]
        medium_title = f"Medium — {lesson.title}: сумма кратных"
        medium_description = (
            f"**Практика по теме «{lesson.title}».**\n\nНа вход подаётся одно целое число `n`. "
            f"Найдите сумму чисел от 1 до n, делящихся на `{divisor}`.\n\n"
            "**Вход:** одно целое число  \n**Выход:** сумма"
        )
        medium_hints = [f"Напишите цикл for с шагом {divisor}.", "Начните сумму с 0."]
        hard_title = f"Hard — {lesson.title}: алгоритм подсчёта простых"
        hard_description = (
            f"**Практика по теме «{lesson.title}».**\n\nНа вход подаётся одно целое число `n`. "
            "Посчитайте количество простых чисел от 1 до n. "
            "Используйте решето Эратосфена.\n\n"
            "**Вход:** одно целое число  \n**Выход:** количество простых чисел"
        )
        hard_hints = ["Массив решета имеет длину n + 1.", "Оптимизируйте условием i * i <= n."]
    else:
        prefix = f"{lesson.title} mavzusi bo‘yicha amaliy mashq"
        easy_title = f"Easy — {lesson.title}: arifmetik transformatsiya"
        easy_description = (
            f"**{prefix}.**\n\nKiritishda bitta butun son `n` beriladi. "
            f"Natijani `n * 2 + {easy_offset}` formula bo‘yicha hisoblab chiqaring.\n\n"
            "**Kirish:** bitta butun son  \n**Chiqish:** bitta butun son"
        )
        easy_hints = ["stdin ni Number ga aylantirishni unutmang.", f"Formula: n * 2 + {easy_offset}."]
        medium_title = f"Medium — {lesson.title}: karralilar yig‘indisi"
        medium_description = (
            f"**{prefix}.**\n\nKiritishda bitta butun son `n` beriladi. "
            f"1 dan n gacha `{divisor}` ga bo‘linadigan sonlar yig‘indisini toping.\n\n"
            "**Kirish:** bitta butun son  \n**Chiqish:** yig‘indi"
        )
        medium_hints = [f"for siklni {divisor} qadam bilan yozing.", "Yig‘indini 0 dan boshlang."]
        hard_title = f"Hard — {lesson.title}: tub sonlar algoritmi"
        hard_description = (
            f"**{prefix}.**\n\nKiritishda bitta butun son `n` beriladi. "
            "1 dan n gacha bo‘lgan tub sonlar sonini hisoblang. "
            "Eratosthenes elagidan foydalaning.\n\n"
            "**Kirish:** bitta butun son  \n**Chiqish:** tub sonlar soni"
        )
        hard_hints = ["Elak massivi n + 1 uzunlikda bo‘ladi.", "i * i <= n sharti yordamida optimallashtiring."]
    tasks = [
        {
            "slug": "easy",
            "title": easy_title,
            "description": easy_description,
            "difficulty": "easy",
            "starter_code": "const fs = require('fs');\nconst n = Number(fs.readFileSync(0, 'utf8').trim());\n// TODO: natijani hisoblang\nconst result = 0;\nconsole.log(result);\n",
            "solution_code": f"const fs = require('fs');\nconst n = Number(fs.readFileSync(0, 'utf8').trim());\nconsole.log(n * 2 + {easy_offset});\n",
            "hints": easy_hints,
            "xp_reward": 50,
            "tests": tests["easy"],
            "language": "javascript",
        },
        {
            "slug": "medium",
            "title": medium_title,
            "description": medium_description,
            "difficulty": "medium",
            "starter_code": "const fs = require('fs');\nconst n = Number(fs.readFileSync(0, 'utf8').trim());\nlet total = 0;\n// TODO: yig‘indini hisoblang\nconsole.log(total);\n",
            "solution_code": (
                "const fs = require('fs');\n"
                "const n = Number(fs.readFileSync(0, 'utf8').trim());\n"
                "let total = 0;\n"
                f"for (let value = {divisor}; value <= n; value += {divisor}) total += value;\n"
                "console.log(total);\n"
            ),
            "hints": medium_hints,
            "xp_reward": 100,
            "tests": tests["medium"],
            "language": "javascript",
        },
        {
            "slug": "hard",
            "title": hard_title,
            "description": hard_description,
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
            "hints": hard_hints,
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


def _sql_task_payload(lesson, course, lesson_index: int, lang: str = "uz") -> list[dict]:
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
    if lang == "en":
        common = (
            "### Available tables\n\n"
            "`learners(id, username, xp, track)` and `projects(id, learner_id, title, score)`.\n\n"
            "Write a single `SELECT` query only. Result rows are compared separated by `|`."
        )
        easy_title = f"Easy — {lesson.title}: filtering with WHERE"
        easy_description = f"Print usernames of learners whose XP is greater than or equal to `{threshold}`, ordered alphabetically.\n\n{common}"
        easy_hints = ["Use the WHERE xp >= ... condition.", "ORDER BY username sorts the result."]
        medium_title = f"Medium — {lesson.title}: GROUP BY report"
        medium_description = f"Print the sum of XP per track in a column named `total_xp`, ordered descending, breaking ties by track name.\n\n{common}"
        medium_hints = ["Use GROUP BY track.", "ORDER BY total_xp DESC, track."]
        hard_title = f"Hard — {lesson.title}: JOIN and conditional selection"
        hard_description = f"Print learner username and project title for projects with score greater than or equal to `{project_threshold}`. Order by username, then project title.\n\n{common}"
        hard_hints = ["Write the JOIN condition using learner_id and id.", "Use WHERE p.score >= ... and ORDER BY l.username, p.title."]
    elif lang == "ru":
        common = (
            "### Доступные таблицы\n\n"
            "`learners(id, username, xp, track)` и `projects(id, learner_id, title, score)`.\n\n"
            "Напишите только один запрос `SELECT`. Строки результата сравниваются с разделителем `|`."
        )
        easy_title = f"Easy — {lesson.title}: фильтрация через WHERE"
        easy_description = f"Выведите username learner'ов, у которых XP больше или равно `{threshold}`, в алфавитном порядке.\n\n{common}"
        easy_hints = ["Используйте условие WHERE xp >= ...", "ORDER BY username сортирует результат."]
        medium_title = f"Medium — {lesson.title}: отчёт GROUP BY"
        medium_description = f"Выведите сумму XP по каждому track в столбце `total_xp` по убыванию, при равенстве — по названию track.\n\n{common}"
        medium_hints = ["Используется GROUP BY track.", "ORDER BY total_xp DESC, track."]
        hard_title = f"Hard — {lesson.title}: JOIN и условный отбор"
        hard_description = f"Для проектов со score больше или равно `{project_threshold}` выведите username learner'а и название проекта. Сначала по username, затем по названию проекта.\n\n{common}"
        hard_hints = ["Условие JOIN пишите через learner_id и id.", "WHERE p.score >= ... и ORDER BY l.username, p.title."]
    else:
        common = (
            "### Mavjud jadvallar\n\n"
            "`learners(id, username, xp, track)` va `projects(id, learner_id, title, score)`.\n\n"
            "Faqat bitta `SELECT` so‘rovini yozing. Natija satrlari `|` bilan ajratilgan holda solishtiriladi."
        )
        easy_title = f"Easy — {lesson.title}: WHERE bilan filtrlash"
        easy_description = f"XP qiymati `{threshold}` dan katta yoki unga teng learnerlarning username larini alifbo tartibida chiqaring.\n\n{common}"
        easy_hints = ["WHERE xp >= ... shartini ishlating.", "ORDER BY username natijani tartiblaydi."]
        medium_title = f"Medium — {lesson.title}: GROUP BY hisoboti"
        medium_description = f"Har bir track bo‘yicha XP yig‘indisini `total_xp` ustunida chiqaring va kamayish tartibida, teng bo‘lsa track nomi bo‘yicha tartiblang.\n\n{common}"
        medium_hints = ["GROUP BY track ishlatiladi.", "ORDER BY total_xp DESC, track."]
        hard_title = f"Hard — {lesson.title}: JOIN va shartli tanlov"
        hard_description = f"Score qiymati `{project_threshold}` dan katta yoki teng bo‘lgan loyihalar uchun learner username va loyiha nomini chiqaring. Avval username, keyin loyiha nomi bo‘yicha tartiblang.\n\n{common}"
        hard_hints = ["JOIN shartini learner_id va id orqali yozing.", "WHERE p.score >= ... va ORDER BY l.username, p.title."]
    tasks = [
        {
            "slug": "easy",
            "title": easy_title,
            "description": easy_description,
            "difficulty": "easy",
            "starter_code": "-- Faqat SELECT so‘rovi\nSELECT username FROM learners WHERE ... ORDER BY username;\n",
            "solution_code": easy_query,
            "hints": easy_hints,
            "xp_reward": 50,
            "tests": [(_sql_expected(f, easy_query), f) for f in fixtures],
            "language": "sql",
            "fixture_sql": fixtures[0],
        },
        {
            "slug": "medium",
            "title": medium_title,
            "description": medium_description,
            "difficulty": "medium",
            "starter_code": "-- Faqat SELECT so‘rovi\nSELECT track, SUM(xp) AS total_xp FROM learners GROUP BY track ORDER BY ...;\n",
            "solution_code": medium_query,
            "hints": medium_hints,
            "xp_reward": 100,
            "tests": [(_sql_expected(f, medium_query), f) for f in fixtures],
            "language": "sql",
            "fixture_sql": fixtures[0],
        },
        {
            "slug": "hard",
            "title": hard_title,
            "description": hard_description,
            "difficulty": "hard",
            "starter_code": "-- Faqat SELECT so‘rovi\nSELECT l.username, p.title\nFROM learners l\nJOIN projects p ON ...\nWHERE ...\nORDER BY ...;\n",
            "solution_code": hard_query,
            "hints": hard_hints,
            "xp_reward": 200,
            "tests": [(_sql_expected(f, hard_query), f) for f in fixtures],
            "language": "sql",
            "fixture_sql": fixtures[0],
        },
    ]
    return tasks


def build_capstone_payload(course, lang: str = "uz") -> dict:
    """Build one complex, optional course-level capstone coding task."""
    if course.language == "sql":
        sql_seed = (course.order or 1) * 13 + 101
        threshold = 90 + (sql_seed % 30)
        fixtures = [_sql_fixture(sql_seed, variant + 3) for variant in range(3)]
        query = (
            "SELECT track, COUNT(*) AS total_learners, SUM(xp) AS total_xp "
            "FROM learners "
            f"WHERE xp >= {threshold} "
            "GROUP BY track ORDER BY total_xp DESC, track;"
        )
        tests = [(_sql_expected(fixture, query), fixture) for fixture in fixtures]
        if lang == "en":
            title = f"Capstone — {course.title}: SQL analytics report"
            description = (
                f"**Final capstone task for the “{course.title}” course.**\n\n"
                "The tables `learners(id, username, xp, track)` and `projects(id, learner_id, title, score)` are available. "
                f"For learners with XP greater than or equal to `{threshold}`, group by track, "
                "show the number of learners and total XP per track, and sort by total XP descending, then by track name.\n\n"
                "Write a single `SELECT` query only."
            )
            hints = ["Use GROUP BY track.", f"Filter rows with WHERE xp >= {threshold}."]
        elif lang == "ru":
            title = f"Capstone — {course.title}: аналитический SQL-отчёт"
            description = (
                f"**Итоговое capstone-задание курса «{course.title}».**\n\n"
                "Доступны таблицы `learners(id, username, xp, track)` и `projects(id, learner_id, title, score)`. "
                f"Для learner'ов с XP больше или равно `{threshold}` сгруппируйте по track, "
                "выведите количество learner'ов и сумму XP по каждому track, отсортируйте по сумме XP по убыванию, затем по названию track.\n\n"
                "Напишите только один запрос `SELECT`."
            )
            hints = ["Используйте GROUP BY track.", f"Фильтруйте строки через WHERE xp >= {threshold}."]
        else:
            title = f"Capstone — {course.title}: SQL analitik hisobot"
            description = (
                f"**{course.title} kursi uchun yakuniy capstone vazifasi.**\n\n"
                "`learners(id, username, xp, track)` va `projects(id, learner_id, title, score)` jadvallari mavjud. "
                f"XP qiymati `{threshold}` dan katta yoki unga teng learnerlarni track bo‘yicha guruhlab, "
                "har bir track uchun learnerlar soni va XP yig‘indisini chiqaring; XP yig‘indisi kamayish tartibida, teng bo‘lsa track nomi bo‘yicha tartiblang.\n\n"
                "Faqat bitta `SELECT` so‘rovini yozing."
            )
            hints = ["GROUP BY track ishlatiladi.", f"WHERE xp >= {threshold} sharti bilan filtrlang."]
        return {
            "slug": "capstone",
            "title": title[:220],
            "description": description,
            "difficulty": "hard",
            "starter_code": "-- Faqat SELECT so‘rovi\nSELECT ...;\n",
            "solution_code": query,
            "hints": hints,
            "xp_reward": 300,
            "tests": tests,
            "language": "sql",
            "fixture_sql": fixtures[0],
            "order": 4,
            "is_required": False,
        }

    seed = (course.order or 1) * 3 + len(course.title)
    threshold = 10 + (seed % 7) * 5
    input_fixtures = [
        "5\n3 12 25 -4 18\n",
        "9\n10 11 14 19 23 2 30 -7 45\n",
        "3\n5 8 13\n",
    ]

    def expected_for(text: str) -> str:
        values = [int(token) for token in text.split()]
        count = values[0] if values else 0
        selected = [value for value in values[1 : count + 1] if value >= threshold]
        return f"{len(selected)} {sum(selected)}"

    tests = [(text, expected_for(text)) for text in input_fixtures]
    if course.language == "javascript":
        solution_code = (
            "const fs = require('fs');\n"
            "const data = fs.readFileSync(0, 'utf8').trim().split(/\\s+/).filter(Boolean).map(Number);\n"
            "const n = data.length ? data[0] : 0;\n"
            f"const selected = data.slice(1, n + 1).filter((value) => value >= {threshold});\n"
            "console.log(selected.length + ' ' + selected.reduce((sum, value) => sum + value, 0));\n"
        )
        starter_code = (
            "const fs = require('fs');\n"
            "const data = fs.readFileSync(0, 'utf8').trim().split(/\\s+/).filter(Boolean).map(Number);\n"
            "// TODO: capstone hisobotini chiqaring\nconsole.log('0 0');\n"
        )
        language = "javascript"
    else:
        solution_code = (
            "import sys\n\n"
            "data = [int(token) for token in sys.stdin.read().split()]\n"
            "n = data[0] if data else 0\n"
            f"selected = [value for value in data[1:n + 1] if value >= {threshold}]\n"
            "print(len(selected), sum(selected))\n"
        )
        starter_code = (
            "import sys\n\n"
            "data = [int(token) for token in sys.stdin.read().split()]\n"
            "# TODO: capstone hisobotini chiqaring\nprint('0 0')\n"
        )
        language = "python"

    if lang == "en":
        title = f"Capstone — {course.title}: final data report"
        description = (
            f"**Final practical capstone task for the “{course.title}” course.**\n\n"
            "The input contains an integer `n`, followed by `n` integers. "
            f"Find all values greater than or equal to `{threshold}`, then print their count and sum "
            "as `count sum` on one line.\n\n"
            "**Input:** `n` and `n` integers  \n**Output:** `count sum`"
        )
        hints = ["Read all input tokens first.", f"Select values greater than or equal to {threshold}."]
    elif lang == "ru":
        title = f"Capstone — {course.title}: итоговый отчёт по данным"
        description = (
            f"**Итоговое практическое capstone-задание курса «{course.title}».**\n\n"
            "На вход подаётся целое число `n`, затем `n` целых чисел. "
            f"Найдите все значения больше или равные `{threshold}`, затем выведите их количество и сумму "
            "в формате `count sum` в одной строке.\n\n"
            "**Вход:** `n` и `n` целых чисел  \n**Выход:** `count sum`"
        )
        hints = ["Сначала прочитайте все входные токены.", f"Отберите значения больше или равные {threshold}."]
    else:
        title = f"Capstone — {course.title}: yakuniy ma’lumot hisoboti"
        description = (
            f"**{course.title} kursi uchun yakuniy amaliy capstone vazifasi.**\n\n"
            "Kiritishda avval butun son `n`, so‘ngra `n` ta butun son beriladi. "
            f"Qiymati `{threshold}` dan katta yoki unga teng bo‘lgan sonlar sonini va ularning yig‘indisini topib, "
            "bitta qatorda `son yig‘indi` ko‘rinishida chiqaring.\n\n"
            "**Kirish:** `n` va `n` ta butun son  \n**Chiqish:** `son yig‘indi`"
        )
        hints = ["Avval barcha sonlarni o‘qib oling.", f"Faqat {threshold} dan katta yoki teng qiymatlarni tanlang."]

    return {
        "slug": "capstone",
        "title": title[:220],
        "description": description,
        "difficulty": "hard",
        "starter_code": starter_code,
        "solution_code": solution_code,
        "hints": hints,
        "xp_reward": 300,
        "tests": tests,
        "language": language,
        "order": 4,
        "is_required": False,
    }


def build_task_payloads(course, lesson, lesson_index: int, lang: str = "uz") -> list[dict]:
    if course.language == "sql":
        return _sql_task_payload(lesson, course, lesson_index, lang)
    if course.language == "javascript":
        return _javascript_task_payload(lesson, course, lesson_index, lang)
    return _python_task_payload(lesson, course, lesson_index, lang)
