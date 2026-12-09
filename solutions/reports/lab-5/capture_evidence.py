"""Capture real kubectl/HTTP output and render it as legible terminal-style figures.

Запуск из каталога solutions/reports/lab-5 при развёрнутом стеке:

    kubectl port-forward svc/fedchenko-app 8080:80
    kubectl port-forward -n ingress-nginx svc/ingress-nginx-controller 8081:80
    python capture_evidence.py

Скрипт выполняет команды и curl-запросы, сохраняет вывод в step-*.txt и рисует
по нему step-*.png.
"""

from pathlib import Path
import subprocess
import sys
import time

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent / "assist-py"
FONT_PATH = "C:/Windows/Fonts/consola.ttf"
EMOJI_PATH = "C:/Windows/Fonts/seguiemj.ttf"
FONT_SIZE = 22
LINE_HEIGHT = 34
WIDTH = 1900
APP_URL = "http://127.0.0.1:8080"
INGRESS_URL = "http://127.0.0.1:8081"


def sh(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=APP, capture_output=True, text=True, encoding="utf-8", errors="replace")


def run(*args: str) -> str:
    result = sh(*args)
    output = result.stdout.rstrip()
    if result.stderr.strip():
        output += "\n" + result.stderr.strip()
    return f"$ {' '.join(args)}\n{output}\n"


def curl(label: str, *args: str) -> str:
    result = sh("curl.exe", *args)
    return f"$ curl {' '.join(args)}   # {label}\n{result.stdout.strip()}\n"


def save(name: str, transcript: str) -> None:
    (HERE / f"{name}.txt").write_text(transcript, encoding="utf-8")
    font = ImageFont.truetype(FONT_PATH, FONT_SIZE)
    emoji_font = ImageFont.truetype(EMOJI_PATH, FONT_SIZE)
    # Ширина символа моноширинного шрифта - в пикселях, чтобы строки не рвались.
    char_width = font.getlength("M")
    wrap = int((WIDTH - 56) / char_width)
    lines: list[str] = []
    for line in transcript.splitlines():
        lines.extend(_wrap(line, wrap) or [""])
    image = Image.new("RGB", (WIDTH, max(190, LINE_HEIGHT * len(lines) + 52)), "#171b22")
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        colour = "#8ce9b4" if line.startswith("$") else "#e8edf2"
        _draw_line(draw, 28, 22 + LINE_HEIGHT * i, line, font, emoji_font, char_width, colour)
    image.save(HERE / f"{name}.png")
    print(f"saved {name}.png ({len(lines)} lines)")


def _is_wide(char: str) -> bool:
    """Эмодзи занимают в терминале две ячейки и рисуются отдельным шрифтом."""
    return ord(char) > 0x2000 and not ("\u0400" <= char <= "\u04ff")


def _display_width(text: str) -> int:
    return sum(2 if _is_wide(char) else 1 for char in text)


def _draw_line(draw, x, y, text: str, font, emoji_font, char_width: float, colour: str) -> None:
    cursor = x
    for char in text:
        if _is_wide(char):
            draw.text((cursor, y), char, font=emoji_font, fill=colour)
            cursor += char_width * 2
        else:
            draw.text((cursor, y), char, font=font, fill=colour)
            cursor += char_width


def _wrap(line: str, width: int) -> list[str]:
    if _display_width(line) <= width:
        return [line]
    parts: list[str] = []
    current = ""
    for word in line.split(" "):
        candidate = f"{current} {word}" if current else word
        if _display_width(candidate) <= width:
            current = candidate
            continue
        if current:
            parts.append(current)
        # Слово без пробелов (например, JSON) рвём посимвольно по ширине строки.
        while _display_width(word) > width:
            cut, used = 0, 0
            while cut < len(word):
                step = 2 if _is_wide(word[cut]) else 1
                if used + step > width:
                    break
                used += step
                cut += 1
            parts.append(word[:cut])
            word = word[cut:]
        current = word
    parts.append(current)
    return parts


def wait_ready(timeout: float = 240.0) -> None:
    """Wait until PostgreSQL/Redis pods are ready and /health reports the database."""
    deadlines = time.time() + timeout
    subprocess.run(("kubectl", "wait", "--for=condition=ready", "pod", "-l", "app=fedchenko-postgres", "--timeout=180s"),
                   cwd=APP, capture_output=True, text=True)
    subprocess.run(("kubectl", "wait", "--for=condition=ready", "pod", "-l", "app=fedchenko-app", "--timeout=180s"),
                   cwd=APP, capture_output=True, text=True)
    while time.time() < deadlines:
        body = sh("curl.exe", "-sS", f"{APP_URL}/health").stdout
        if '"database":"connected"' in body and '"redis":true' in body:
            return
        time.sleep(3)
    sys.exit("health did not become ready")


def pods_by_label(label: str) -> list[str]:
    return sh("kubectl", "get", "pods", "-l", label, "-o", "jsonpath={.items[*].metadata.name}").stdout.split()


wait_ready()
app_pod = pods_by_label("app=fedchenko-app")[0]

save("step-01-pods", "\n".join([
    run("kubectl", "get", "nodes"),
    run("kubectl", "get", "all"),
    run("kubectl", "get", "pvc"),
]))

save("step-02-service", "\n".join([
    run("kubectl", "get", "pods", "-l", "app=fedchenko-app", "-o", "custom-columns=NAME:.metadata.name,IP:.status.podIP,READY:.status.containerStatuses[0].ready"),
    curl("главная страница, hostname - имя пода", "-sS", f"{APP_URL}/"),
]))

save("step-03-health", "\n".join([
    curl("статус PostgreSQL и Redis", "-sS", f"{APP_URL}/health"),
]))

save("step-04-cache", "\n".join([
    run("kubectl", "exec", "deploy/fedchenko-redis", "--", "redis-cli", "DEL", "weather:fedchenko:moscow"),
    curl("первый запрос, source=api", "-sS", f"{APP_URL}/weather/Moscow"),
    curl("повторный запрос, source=cache", "-sS", f"{APP_URL}/weather/Moscow"),
    curl("статистика кэша", "-sS", f"{APP_URL}/cache/stats"),
    run("kubectl", "exec", "deploy/fedchenko-redis", "--", "redis-cli", "KEYS", "weather:*"),
    run("kubectl", "exec", "deploy/fedchenko-redis", "--", "redis-cli", "TTL", "weather:fedchenko:moscow"),
]))

note = APP / "note.json"
note.write_text('{"text": "Заметка из Kubernetes"}', encoding="utf-8")
save("step-05-notes", "\n".join([
    curl("сохранение заметки", "-sS", "-X", "POST", f"{APP_URL}/notes",
         "-H", "Content-Type: application/json", "--data-binary", "@note.json"),
    curl("чтение заметок из PostgreSQL", "-sS", f"{APP_URL}/notes"),
]))
note.unlink()

describe = sh("kubectl", "describe", "pod", app_pod).stdout
keys = ("Name:", "Ready:", "Initialized", "ContainersReady", "PodScheduled",
        "Readiness:", "Liveness:", "Restart Count", "Image:", "State:")
filtered = "\n".join(line.strip() for line in describe.splitlines() if any(k in line for k in keys))
save("step-06-probes", "\n".join([
    f'$ kubectl describe pod {app_pod} | Select-String "Ready|Readiness|Liveness|Restart|Image"',
    filtered,
    curl("ответ пробы", "-sS", f"{APP_URL}/health"),
]))

save("step-07-ingress", "\n".join([
    run("kubectl", "get", "ingress"),
    run("kubectl", "describe", "ingress", "fedchenko-app-ingress"),
    curl("запрос через Ingress по Host", "-sS", "-H", "Host: fedchenko.local", f"{INGRESS_URL}/health"),
]))

save("step-08-replicas", "\n".join([
    run("kubectl", "get", "pods", "-l", "app=fedchenko-app", "-o", "wide"),
    run("kubectl", "exec", "deploy/fedchenko-app", "--", "python", "-c",
        "import urllib.request,json;print('\\n'.join(json.loads(urllib.request.urlopen('http://fedchenko-app/').read())['hostname'] for _ in range(6)))"),
]))

deleted = run("kubectl", "delete", "pod", "-l", "app=fedchenko-postgres")
after_delete = run("kubectl", "get", "pods")
wait_ready()
notes_after = curl("заметки пережили пересоздание пода БД", "-sS", f"{APP_URL}/notes")
save("step-09-pvc", "\n".join([deleted, after_delete, notes_after]))
