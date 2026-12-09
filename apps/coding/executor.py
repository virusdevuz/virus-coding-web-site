from __future__ import annotations

import glob
import json
import logging
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psutil
from django.conf import settings

from .models import CodingTask, TestCase

logger = logging.getLogger("apps.coding.executor")

MAX_CODE_BYTES = 50_000
MAX_STDIN_BYTES = 8_000
MAX_TESTS = 30


class ExecutionError(RuntimeError):
    pass


class ExecutionUnavailable(ExecutionError):
    pass


@dataclass
class RawExecution:
    stdout: str
    stderr: str
    exit_code: int | None
    timed_out: bool
    memory_kb: int
    duration_ms: int
    output_limit_exceeded: bool = False


def _kill_process_tree(process: subprocess.Popen) -> None:
    try:
        parent = psutil.Process(process.pid)
        for child in parent.children(recursive=True):
            try:
                child.kill()
            except psutil.Error:
                pass
        parent.kill()
    except psutil.Error:
        pass


def _limited_reader(stream, max_bytes: int, result: dict, key: str):
    chunks = []
    total = 0
    try:
        while True:
            chunk = stream.read(4096)
            if not chunk:
                break
            total += len(chunk)
            if total <= max_bytes:
                chunks.append(chunk)
            else:
                remaining = max(0, max_bytes - (total - len(chunk)))
                if remaining:
                    chunks.append(chunk[:remaining])
                result["limit"] = True
                break
    except (ValueError, OSError):
        pass
    finally:
        result[key] = b"".join(chunks)
        try:
            stream.close()
        except OSError:
            pass


def _run_process(command: list[str], cwd: Path, stdin_data: str, timeout: int, memory_mb: int) -> RawExecution:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUNBUFFERED": "1",
        "NODE_OPTIONS": f"--max-old-space-size={max(32, memory_mb)}",
        "HOME": str(cwd),
        "TMP": str(cwd),
        "TEMP": str(cwd),
        "LANG": "C.UTF-8",
    }
    preexec_fn = None
    startupinfo = None
    creationflags = 0
    if os.name == "posix":
        import resource

        def _limits():
            os.setsid()
            resource.setrlimit(resource.RLIMIT_CPU, (timeout, timeout + 1))
            resource.setrlimit(resource.RLIMIT_AS, (memory_mb * 1024 * 1024, memory_mb * 1024 * 1024))
            resource.setrlimit(resource.RLIMIT_FSIZE, (10 * 1024 * 1024, 10 * 1024 * 1024))
            resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))

        preexec_fn = _limits
    else:
        for key in ("SystemRoot", "WINDIR", "COMSPEC", "PATHEXT", "USERPROFILE", "PROGRAMDATA"):
            if os.environ.get(key):
                env[key] = os.environ[key]
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP
    started = time.monotonic()
    process = subprocess.Popen(
        command,
        cwd=str(cwd),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        preexec_fn=preexec_fn,
        startupinfo=startupinfo,
        creationflags=creationflags,
        shell=False,
    )
    if process.stdin:
        try:
            process.stdin.write(stdin_data.encode("utf-8")[:MAX_STDIN_BYTES])
            process.stdin.close()
        except (BrokenPipeError, OSError):
            pass
    output: dict[str, Any] = {"stdout": b"", "stderr": b"", "limit": False}
    out_thread = threading.Thread(
        target=_limited_reader,
        args=(process.stdout, settings.CODE_EXECUTION_MAX_OUTPUT, output, "stdout"),
        daemon=True,
    )
    err_thread = threading.Thread(
        target=_limited_reader,
        args=(process.stderr, settings.CODE_EXECUTION_MAX_OUTPUT, output, "stderr"),
        daemon=True,
    )
    out_thread.start()
    err_thread.start()
    timed_out = False
    peak_kb = 0
    deadline = started + max(1, timeout)
    try:
        monitor = psutil.Process(process.pid)
        while process.poll() is None:
            if time.monotonic() > deadline:
                timed_out = True
                _kill_process_tree(process)
                break
            if output.get("limit"):
                _kill_process_tree(process)
                break
            try:
                mem_kb = monitor.memory_info().rss // 1024
                peak_kb = max(peak_kb, mem_kb)
                if mem_kb > memory_mb * 1024:
                    output["limit"] = True
                    _kill_process_tree(process)
                    break
            except psutil.Error:
                break
            time.sleep(0.02)
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            _kill_process_tree(process)
            process.wait(timeout=2)
    finally:
        out_thread.join(timeout=2)
        err_thread.join(timeout=2)
        if process.poll() is None:
            _kill_process_tree(process)
    duration_ms = int((time.monotonic() - started) * 1000)
    return RawExecution(
        stdout=output["stdout"].decode("utf-8", errors="replace"),
        stderr=output["stderr"].decode("utf-8", errors="replace"),
        exit_code=process.returncode,
        timed_out=timed_out,
        memory_kb=peak_kb,
        duration_ms=duration_ms,
        output_limit_exceeded=bool(output.get("limit")),
    )


def _judge0_execute(language: str, code: str, stdin_data: str, timeout: int, memory_mb: int) -> RawExecution:
    if not settings.CODE_EXECUTION_API_URL:
        raise ExecutionUnavailable("CODE_EXECUTION_API_URL sozlanmagan.")
    language_ids = {"python": 113, "javascript": 102}
    if language not in language_ids:
        raise ExecutionUnavailable("Bu til Judge0 orqali qo‘llab-quvvatlanmaydi.")
    import requests

    if language == "javascript":
        import json

        prefix = (
            "const stdin = " + json.dumps(stdin_data) + ";\n"
            "const lines = stdin.replace(/\\r\\n/g, '\\n').split('\\n');\n"
            "if (!stdin || stdin.endsWith('\\n')) lines.pop();\n"
            "let inputIndex = 0;\n"
            "const readline = () => lines[inputIndex++];\n"
            "const prompt = () => readline() ?? null;\n"
        )
        code = (
            prefix
            + "\n(async function(stdin, readline, prompt) {\n"
            + code
            + "\n})(stdin, readline, prompt).catch(error => {"
            + "console.error(error); process.exitCode = 1; });\n"
        )

    payload = {
        "source_code": code,
        "language_id": language_ids[language],
        "stdin": stdin_data,
        "cpu_time_limit": max(1, timeout),
        "wall_time_limit": max(1, timeout + 1),
        "memory_limit": memory_mb * 1024,
        "enable_network": False,
    }
    headers = {"Content-Type": "application/json"}
    if settings.CODE_EXECUTION_API_KEY:
        headers["X-Auth-Token"] = settings.CODE_EXECUTION_API_KEY
    from django.core.cache import cache

    base = settings.CODE_EXECUTION_API_URL.rstrip("/")
    if base != "https://api.onlinecompiler.io/api/judge0":
        raise ExecutionUnavailable("API manzili noto‘g‘ri.")

    if not settings.CODE_EXECUTION_API_KEY:
        raise ExecutionUnavailable("API kaliti sozlanmagan.")

    key = "onlinecompiler:global:minute"
    try:
        cache.add(key, 0, timeout=60)
        count = cache.incr(key)
    except Exception as exc:
        raise ExecutionUnavailable("Limit xizmati ishlamayapti.") from exc

    if count > 10:
        raise ExecutionUnavailable("Umumiy limit tugadi. Keyinroq urinib ko‘ring.")
    import redis

    slot = None
    try:
        client = redis.Redis.from_url(
            settings.REDIS_URL,
            socket_timeout=2,
            socket_connect_timeout=2,
        )
        for i in range(2):
            lock = client.lock(
                f"onlinecompiler:slot:{i}",
                timeout=120,
            )
            if lock.acquire(blocking=False):
                slot = lock
                break
    except Exception as exc:
        raise ExecutionUnavailable("Limit xizmati ishlamayapti.") from exc

    if slot is None:
        raise ExecutionUnavailable("Xizmat band. Keyinroq urinib ko‘ring.")

    started = time.monotonic()
    try:
        response = requests.post(
            f"{base}/submissions?base64_encoded=false&wait=true",
            json=payload,
            headers=headers,
            timeout=timeout + 10,
            allow_redirects=False,
        )
        response.raise_for_status()
        data = response.json()
    except Exception as exc:  # noqa: BLE001
        logger.exception("Judge0 execution failed")
        raise ExecutionUnavailable("Kod bajarish xizmatiga ulanib bo‘lmadi.") from exc
    finally:
        try:
            slot.release()
        except redis.exceptions.RedisError:
            logger.warning("API slot release failed")

    status = (data.get("status") or {}).get("description", "")
    stderr = data.get("stderr") or data.get("compile_output") or ""
    timed_out = "Time Limit" in status
    output_limit = settings.CODE_EXECUTION_MAX_OUTPUT
    output_exceeded = (
        len(data.get("stdout") or "") > output_limit
        or len(stderr or "") > output_limit
    )
    return RawExecution(
        stdout=(data.get("stdout") or "")[: settings.CODE_EXECUTION_MAX_OUTPUT],
        stderr=(stderr or "")[: settings.CODE_EXECUTION_MAX_OUTPUT],
        exit_code=0 if (data.get("status") or {}).get("id", data.get("status_id")) == 3 else 1,
        timed_out=timed_out,
        output_limit_exceeded=output_exceeded,
        memory_kb=int(data.get("memory") or 0),
        duration_ms=int(float(data.get("time") or 0) * 1000) or int((time.monotonic() - started) * 1000),
    )


def _execute_sql(code: str, fixture: str, timeout: int) -> RawExecution:
    if len(code.encode("utf-8")) > MAX_CODE_BYTES:
        raise ExecutionError("Kod juda katta.")
    stripped = code.strip()
    lowered = stripped.lower()
    if not (lowered.startswith("select") or lowered.startswith("with")):
        return RawExecution("", "Faqat SELECT yoki WITH so‘rovlariga ruxsat berilgan.", 1, False, 0, 0)
    if ";" in stripped.rstrip(";").strip() or "\x00" in code:
        return RawExecution("", "Bitta SELECT so‘rovi yuboring.", 1, False, 0, 0)
    connection = sqlite3.connect(":memory:")
    started = time.monotonic()
    try:
        if fixture:
            connection.executescript(fixture)
        deadline = started + max(0.5, timeout)

        def progress():
            return 1 if time.monotonic() > deadline else 0

        connection.set_progress_handler(progress, 10_000)
        forbidden_actions = {
            sqlite3.SQLITE_ATTACH,
            sqlite3.SQLITE_DETACH,
            sqlite3.SQLITE_PRAGMA,
            sqlite3.SQLITE_INSERT,
            sqlite3.SQLITE_UPDATE,
            sqlite3.SQLITE_DELETE,
            sqlite3.SQLITE_ALTER_TABLE,
            sqlite3.SQLITE_DROP_TABLE,
            sqlite3.SQLITE_CREATE_TABLE,
        }

        def authorizer(action, arg1, arg2, dbname, source):
            if action in forbidden_actions:
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        connection.set_authorizer(authorizer)
        cursor = connection.cursor()
        cursor.execute(stripped)
        rows = cursor.fetchmany(1000)
        lines = ["|".join("NULL" if value is None else str(value) for value in row) for row in rows]
        stdout = "\n".join(lines)
        duration = int((time.monotonic() - started) * 1000)
        timed_out = duration >= timeout * 1000
        return RawExecution(stdout, "" if not timed_out else "So‘rov vaqti tugadi.", 0, timed_out, 0, duration)
    except sqlite3.Error as exc:
        return RawExecution("", str(exc)[:1000], 1, False, 0, int((time.monotonic() - started) * 1000))
    finally:
        connection.close()


def execute_raw(language: str, code: str, stdin_data: str = "", fixture_sql: str = "", timeout: int | None = None, memory_mb: int | None = None) -> RawExecution:
    if len(code.encode("utf-8")) > MAX_CODE_BYTES:
        raise ExecutionError("Kod hajmi 50 KB dan oshmasligi kerak.")
    if len(stdin_data.encode("utf-8")) > MAX_STDIN_BYTES:
        raise ExecutionError("Kirish ma’lumoti juda katta.")
    timeout = min(15, max(1, timeout or settings.CODE_EXECUTION_TIMEOUT))
    memory_mb = min(512, max(32, memory_mb or settings.CODE_EXECUTION_MEMORY_MB))
    mode = settings.CODE_EXECUTION_MODE
    if language == "sql":
        if mode == "judge0":
            if len(fixture_sql.encode("utf-8")) > 30000:
                raise ExecutionError("SQL fixture juda katta.")

            remote_code = f"""
import sqlite3

db = sqlite3.connect(":memory:")
try:
    db.executescript({fixture_sql!r})
    db.execute("PRAGMA query_only = ON")
    query = {code!r}
    query = query.strip()

    if not query.lower().startswith(("select", "with")):
        raise ValueError("Only SELECT or WITH allowed")

    cursor = db.execute(query)
    for row in cursor.fetchmany(1000):
        print("|".join("NULL" if v is None else str(v) for v in row))
finally:
    db.close()
"""
            return _judge0_execute(
                "python", remote_code, "", timeout, memory_mb
            )
        if not settings.DEBUG:
            raise ExecutionUnavailable(
                "SQL bajarish vaqtincha o'chirilgan."
            )
        return _execute_sql(code, fixture_sql, timeout)
    if mode == "judge0":
        return _judge0_execute(language, code, stdin_data, timeout, memory_mb)
    if mode != "local":
        raise ExecutionUnavailable("Noma’lum kod bajarish rejimi.")
    if not settings.DEBUG:
        raise ExecutionUnavailable(
            "Productionda lokal kod bajarish o‘chirilgan. Judge0 yoki izolatsiyalangan sandbox kerak."
        )
    with tempfile.TemporaryDirectory(prefix="virus-code-") as temp_dir:
        workdir = Path(temp_dir)
        if language == "python":
            source = workdir / "main.py"
            source.write_text(code, encoding="utf-8")
            command = [sys.executable, "-I", "-u", str(source)]
        elif language == "javascript":
            node = shutil.which("node")
            if not node:
                raise ExecutionUnavailable("Node.js topilmadi.")
            source = workdir / "main.js"
            source.write_text(code, encoding="utf-8")
            command = [node, "--no-warnings", str(source)]
        else:
            raise ExecutionUnavailable("Bu til serverda bajarilmaydi. HTML/CSS uchun previewdan foydalaning.")
        return _run_process(command, workdir, stdin_data, timeout, memory_mb)


def _normalize(value: str) -> str:
    return "\n".join(line.rstrip() for line in value.replace("\r\n", "\n").strip().splitlines())


def _matches(expected: str, actual: str, match_type: str) -> bool:
    if match_type == TestCase.MatchType.EXACT:
        return actual.rstrip() == expected.rstrip()
    if match_type == TestCase.MatchType.CONTAINS:
        return expected.strip() in actual
    return _normalize(expected) == _normalize(actual)


def run_against_tests(task: CodingTask, code: str) -> dict:
    test_cases = list(
        task.test_cases.order_by("order")[:MAX_TESTS + 1]
    )
    if len(test_cases) > MAX_TESTS:
        raise ExecutionError("Testlar soni limitdan oshgan.")
    if not test_cases:
        raise ExecutionError("Bu vazifa uchun testlar sozlanmagan.")
    results = []
    passed = 0
    first_stdout = ""
    first_stderr = ""
    visible_captured = False
    total_time = 0
    max_memory = 0
    for index, test in enumerate(test_cases):
        sql_fixture = test.input_data if task.language == CodingTask.Language.SQL and test.input_data else task.fixture_sql
        raw = execute_raw(
            task.language,
            code,
            stdin_data="" if task.language == CodingTask.Language.SQL else test.input_data,
            fixture_sql=sql_fixture,
            timeout=task.time_limit_seconds,
            memory_mb=task.memory_limit_mb,
        )
        if not test.is_hidden and not visible_captured:
            first_stdout = raw.stdout
            first_stderr = raw.stderr
            visible_captured = True
        total_time += raw.duration_ms
        max_memory = max(max_memory, raw.memory_kb)
        ok = False
        message = ""
        if raw.timed_out:
            message = "Vaqt limiti oshib ketdi."
            status = "timeout"
        elif raw.output_limit_exceeded:
            message = "Chiqish limiti oshib ketdi yoki xotira limiti tugadi."
            status = "error"
        elif raw.exit_code != 0:
            message = "Kod xatolik bilan yakunlandi."
            status = "error"
        else:
            ok = _matches(test.expected_output, raw.stdout, test.match_type)
            message = "Test o‘tdi." if ok else "Natija kutilgan qiymatga mos kelmadi."
            status = "passed" if ok else "failed"
        if ok:
            passed += 1
        result = {
            "name": test.name,
            "hidden": test.is_hidden,
            "status": status,
            "message": message,
            "duration_ms": raw.duration_ms,
        }
        if not test.is_hidden:
            result["expected"] = test.expected_output
            result["actual"] = raw.stdout[:2000]
        results.append(result)
    total = len(test_cases)
    if passed == total:
        status = "passed"
    elif any(row["status"] == "timeout" for row in results):
        status = "timeout"
    elif any(row["status"] == "error" for row in results):
        status = "error"
    else:
        status = "failed"
    return {
        "status": status,
        "passed_count": passed,
        "total_count": total,
        "results": results,
        "stdout": first_stdout[: settings.CODE_EXECUTION_MAX_OUTPUT],
        "stderr": first_stderr[: settings.CODE_EXECUTION_MAX_OUTPUT],
        "duration_ms": total_time,
        "memory_kb": max_memory,
    }
