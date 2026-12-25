"""Bounded transfers for a single hosted worker. All routes use server.guard."""

import io
import json
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile
from pathlib import Path
import numpy as np
from flask import abort, request, send_file
import studio

RATE = 48000
WINDOW = 30 * RATE
UPLOAD = 512 * 1024**2
SECONDS = 1800
TOTAL = 3600
TRACKS = 20
PART = 4 * 1024**2
root = Path(tempfile.mkdtemp(prefix="voicecut-"))
active = None


def pcm(x):
    return np.rint(np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()


def cleanup(lock):
    global active
    while True:
        time.sleep(60)
        with lock:
            if active and time.monotonic() - active["time"] > 900:
                shutil.rmtree(active["dir"], ignore_errors=True)
                active = None


def process(path, index, analyze):
    # Include context across boundaries so speech and noise filters warm up.
    samples = path.stat().st_size // 2
    start = index * WINDOW
    if not 0 <= start < samples:
        abort(400)
    lo = max(0, start - RATE)
    end = min(samples, start + WINDOW)
    hi = min(samples, end + RATE)
    raw = np.fromfile(path, dtype="<i2", offset=lo * 2, count=hi - lo)
    x = raw.astype("f") / 32768
    z = studio.denoise(np.pad(x, (0, 4800)))[: len(x)]
    spans = studio.refine(z, analyze(z.tobytes()))
    retries = studio.retries(z, spans)

    def shift(ranges):
        return [
            [round(a * RATE) + lo, round(b * RATE) + lo]
            for a, b in ranges
            if lo + round(b * RATE) > start and lo + round(a * RATE) < end
        ]

    segment = slice(start - lo, end - lo)
    speech = [z[round(a * RATE) : round(b * RATE)] for a, b in spans]
    voice = np.concatenate(speech) if speech else np.empty(0, dtype="f")
    meta = json.dumps(
        dict(
            spans=shift(spans),
            retries=shift(retries),
            power=float(voice @ voice),
            count=len(voice),
            peak=float(np.max(np.abs(z[segment]))),
        )
    ).encode()
    return (
        len(meta).to_bytes(4, "little")
        + meta
        + raw[segment].tobytes()
        + pcm(z[segment]),
        200,
        {"Content-Type": "application/octet-stream"},
    )


def encode(src, folder, manifest, mp3):
    if not isinstance(manifest, list) or not 1 <= len(manifest) <= TRACKS:
        abort(413)
    if any(
        not isinstance(item, list)
        or len(item) != 2
        or not isinstance(item[0], str)
        or type(item[1]) != int
        or item[1] <= 0
        for item in manifest
    ):
        abort(400)
    if sum(item[1] for item in manifest) * 2 != src.stat().st_size:
        abort(400)
    ext = "mp3" if mp3 else "wav"
    out = folder / ("output." + ext)
    archive = folder / "batch.zip"
    with zipfile.ZipFile(archive, "w") as bundle, src.open("rb", buffering=0) as f:
        offset = 0
        for i, (name, n) in enumerate(manifest):
            f.seek(offset)
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "s16le",
                    "-ar",
                    "48000",
                    "-ac",
                    "1",
                    "-i",
                    "pipe:0",
                    "-t",
                    str(n / RATE),
                    *(["-b:a", "192k"] if mp3 else []),
                    str(out),
                ],
                stdin=f,
                check=True,
                timeout=180,
            )
            offset += 2 * n
            if len(manifest) > 1:
                bundle.write(
                    out,
                    str(i + 1) + "-" + re.sub(r"[^\w. -]", "_", name[:100]) + "." + ext,
                )
                out.unlink()
    return send_file(
        out if len(manifest) == 1 else archive, conditional=False, etag=False
    )


def register(app, lock, analyze):
    threading.Thread(target=cleanup, args=(lock,), daemon=True).start()

    @app.post("/media/start/<kind>")
    def begin(kind):
        global active
        if kind not in ("input", "export"):
            abort(400)
        if active:
            abort(429)
        token = secrets.token_hex(16)
        folder = root / token
        folder.mkdir()
        active = dict(token=token, dir=folder, time=time.monotonic(), kind=kind)
        return token

    @app.post("/media/<token>/<action>")
    def handle(token, action):
        global active
        if not active or token != active["token"]:
            abort(404)
        active["time"] = time.monotonic()
        folder = active["dir"]
        src = folder / "source"
        decoded = folder / "decoded"
        if action == "close":
            shutil.rmtree(folder)
            active = None
            return "ok"
        if action == "offset":
            return str(src.stat().st_size if src.exists() else 0)
        if action == "part":
            offset = src.stat().st_size if src.exists() else 0
            if request.args.get("offset", type=int) != offset or decoded.exists():
                abort(409)
            limit = UPLOAD if active["kind"] == "input" else TOTAL * RATE * 2
            if request.content_length > PART or offset + request.content_length > limit:
                abort(413)
            with src.open("ab") as f:
                f.write(request.get_data())
            return "ok"
        if action == "decode" and active["kind"] == "input" and src.exists():
            try:
                subprocess.run(
                    [
                        "ffmpeg",
                        "-y",
                        "-v",
                        "error",
                        "-nostdin",
                        "-protocol_whitelist",
                        "file",
                        "-format_whitelist",
                        "wav,mp3,mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,flac,ogg,aac,aiff,asf,avi,amr",
                        "-i",
                        str(src),
                        "-map",
                        "0:a:0",
                        "-t",
                        str(SECONDS + 1),
                        "-ar",
                        "48000",
                        "-ac",
                        "1",
                        "-f",
                        "s16le",
                        str(decoded),
                    ],
                    check=True,
                    timeout=90,
                )
            except subprocess.CalledProcessError:
                abort(422)
            src.unlink()
            n = decoded.stat().st_size // 2
            if not n:
                abort(422)
            if n > SECONDS * RATE:
                abort(413)
            return dict(samples=n, window=WINDOW)
        if action == "process" and decoded.exists():
            return process(decoded, request.args.get("i", -1, type=int), analyze)
        if action == "finish" and active["kind"] == "export" and src.exists():
            return encode(
                src, folder, request.get_json(), bool(request.args.get("mp3"))
            )
        abort(400)
