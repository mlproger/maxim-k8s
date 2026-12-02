"""Capture scaled-instance HTTP checks, then restore the main stack."""

from pathlib import Path
import subprocess
import textwrap
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent / "assist-py"
SCALE = ["docker", "compose", "-f", "docker-compose.scale.yml"]


def run(*args):
    result = subprocess.run(args, cwd=APP, capture_output=True, text=True, check=True)
    return result.stdout.strip()


run("docker", "compose", "down")
try:
    run(*SCALE, "up", "-d", "--build", "--scale", "app=3")
    ports = [run(*SCALE, "port", "--index", str(i), "app", "8057").rsplit(":", 1)[-1] for i in (1, 2, 3)]
    lines = ["$ docker compose -f docker-compose.scale.yml ps", run(*SCALE, "ps"), ""]
    for port in ports:
        url = f"http://localhost:{port}/health"
        lines += [f"$ curl -sS {url}", run("curl", "-sS", url), ""]
    run("docker", "exec", "fedchenko-redis", "redis-cli", "DEL", "weather:fedchenko:london")
    for port in ports:
        url = f"http://localhost:{port}/weather/London"
        lines += [f"$ curl -sS {url}", run("curl", "-sS", url), ""]
    url = f"http://localhost:{ports[2]}/cache/stats"
    lines += [f"$ curl -sS {url}", run("curl", "-sS", url)]
    transcript = "\n".join(lines) + "\n"
    (HERE / "step-04-shared-cache.txt").write_text(transcript, encoding="utf-8")

    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Menlo.ttc", 22)
    wrapped = []
    for line in transcript.splitlines():
        wrapped.extend(textwrap.wrap(line, width=100, replace_whitespace=False, drop_whitespace=False) or [""])
    image = Image.new("RGB", (1700, 34 * len(wrapped) + 52), "#171b22")
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(wrapped):
        draw.text((28, 22 + 34 * i), line, font=font, fill="#8ce9b4" if line.startswith("$") else "#e8edf2")
    image.save(HERE / "step-04-shared-cache.png")
finally:
    run(*SCALE, "down")
    run("docker", "compose", "up", "-d")
