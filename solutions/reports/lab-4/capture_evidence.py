"""Capture real command output and render it as legible terminal-style figures."""

from pathlib import Path
import subprocess
import textwrap

from PIL import Image, ImageDraw, ImageFont


HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent / "assist-py"
FONT = "/System/Library/Fonts/Supplemental/Menlo.ttc"


def command(label: str, *args: str) -> str:
    result = subprocess.run(args, cwd=APP, capture_output=True, text=True)
    output = result.stdout.strip()
    if result.stderr.strip():
        output += "\n" + result.stderr.strip()
    if result.returncode:
        raise RuntimeError(f"{label}: {output}")
    return f"$ {' '.join(args)}\n{output}\n"


def save(name: str, transcript: str) -> None:
    (HERE / f"{name}.txt").write_text(transcript, encoding="utf-8")
    font = ImageFont.truetype(FONT, 22)
    lines = []
    for line in transcript.splitlines():
        lines.extend(textwrap.wrap(line, width=100, replace_whitespace=False, drop_whitespace=False) or [""])
    image = Image.new("RGB", (1700, max(180, 34 * len(lines) + 52)), "#171b22")
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        draw.text((28, 22 + 34 * i), line, font=font, fill="#e8edf2" if not line.startswith("$") else "#8ce9b4")
    image.save(HERE / f"{name}.png")


save("step-01-basic", "\n".join([
    command("ps", "docker", "compose", "ps"),
    command("root", "curl", "-sS", "http://localhost:8057/"),
    command("health", "curl", "-sS", "http://localhost:8057/health"),
]))
save("step-02-order", "\n".join([
    command("db logs", "docker", "compose", "logs", "--tail=12", "db"),
    command("redis logs", "docker", "compose", "logs", "--tail=12", "redis"),
    command("app logs", "docker", "compose", "logs", "--tail=8", "app"),
]))
command("clear weather key", "docker", "exec", "fedchenko-redis", "redis-cli", "DEL", "weather:fedchenko:moscow")
save("step-03-cache", "\n".join([
    command("first weather", "curl", "-sS", "http://localhost:8057/weather/Moscow"),
    command("second weather", "curl", "-sS", "http://localhost:8057/weather/Moscow"),
    command("stats", "curl", "-sS", "http://localhost:8057/cache/stats"),
    command("redis keys", "docker", "exec", "fedchenko-redis", "redis-cli", "KEYS", "weather:*"),
    command("redis ttl", "docker", "exec", "fedchenko-redis", "redis-cli", "TTL", "weather:fedchenko:moscow"),
]))
save("step-03-network", "\n".join([
    command("network", "docker", "network", "inspect", "fedchenko-backend", "--format", "{{range .Containers}}{{.Name}} {{end}}"),
    command("volume", "docker", "volume", "ls", "--filter", "name=fedchenko"),
]))
scale = (HERE / "step-04-scale.txt").read_text(encoding="utf-8")
save("step-04-scale", "$ docker compose -f docker-compose.scale.yml ps\n" + scale)
save("step-05-final", "\n".join([
    command("date", "date", "+%d.%m.%Y %H:%M:%S %Z"),
    command("user", "whoami"),
    command("host", "hostname"),
    command("ps", "docker", "compose", "ps"),
    command("network", "docker", "network", "ls", "--filter", "name=fedchenko"),
    command("volume", "docker", "volume", "ls", "--filter", "name=fedchenko"),
    command("cache keys", "docker", "exec", "fedchenko-redis", "redis-cli", "KEYS", "weather:*"),
    command("stats", "curl", "-sS", "http://localhost:8057/cache/stats"),
]))
