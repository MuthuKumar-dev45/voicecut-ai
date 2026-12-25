import os
import hmac
import threading
from pathlib import Path

HOSTED = os.getenv("VOICECUT_HOSTED") == "1" or bool(
    os.getenv("RENDER_EXTERNAL_HOSTNAME")
)
PASSWORD = os.getenv("VOICECUT_PASSWORD", "")
if HOSTED and (
    len(PASSWORD) < 20 or not PASSWORD.isascii() or not PASSWORD.isprintable()
):
    raise RuntimeError(
        "Set VOICECUT_PASSWORD to at least 20 printable ASCII characters"
    )
UPLOAD = 10 * 1024**2
SECONDS = 60
EXPORT_SECONDS = 120
TRACKS = 5
job = threading.Lock()
from flask import Flask, request, send_file, abort
import studio
import numpy as np, onnxruntime as ort, subprocess, tempfile, io, zipfile, re

app = Flask(__name__, static_folder=None)
opt = ort.SessionOptions()
opt.intra_op_num_threads = 1
vad = ort.InferenceSession("vad.onnx", opt, providers=["CPUExecutionProvider"])


if HOSTED:
    app.config["MAX_CONTENT_LENGTH"] = EXPORT_SECONDS * 192000 + 65536


@app.get("/healthz")
def health():
    return "ok"


@app.before_request
def guard():
    if request.endpoint == "health":
        return
    if HOSTED:
        host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
        if host and request.host.split(":")[0] != host:
            abort(403)
        auth = request.authorization
        if (
            not auth
            or auth.type != "basic"
            or auth.username != "voicecut"
            or not hmac.compare_digest(
                (auth.password or "").encode(), PASSWORD.encode()
            )
        ):
            return (
                "Sign in to Voicecut",
                401,
                {"WWW-Authenticate": 'Basic realm="Voicecut"'},
            )
    elif request.host != "127.0.0.1:5182":
        abort(403)
    if request.method == "POST":
        if request.headers.get("Sec-Fetch-Site", "none") not in ("same-origin", "none"):
            abort(403)
        if HOSTED:
            if request.headers.get("X-Voicecut") != "1":
                abort(403)
            if request.content_length is None:
                abort(411)
            if request.path == "/load" and request.content_length > UPLOAD:
                abort(413)
            if not job.acquire(blocking=False):
                abort(429)
            request.environ["voicecut.job"] = True


@app.teardown_request
def release(error):
    if request.environ.pop("voicecut.job", False):
        job.release()


@app.after_request
def protect(response):
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
        }
    )
    return response


@app.errorhandler(subprocess.TimeoutExpired)
def timeout(error):
    return "Processing timed out", 504


@app.get("/")
def home():
    if HOSTED:
        return (
            Path("index.html")
            .read_text(encoding="utf8")
            .replace("Local session", "Hosted session")
            .replace(
                'id="bulk">',
                'id="bulk"><p>Files are processed on the hosting server. Max 512 MiB and 30 minutes per file. Export up to 20 tracks and 60 minutes total. Video imports audio only.</p>',
            )
        )
    return send_file("index.html")


def ff(data, *args):
    return subprocess.run(
        ["ffmpeg", "-v", "error", *args, "pipe:1"],
        input=data,
        stdout=subprocess.PIPE,
        check=True,
        timeout=45 if HOSTED else None,
    ).stdout


def analyze(data):
    x = np.frombuffer(data, "<f4")[::3]
    state = np.zeros((2, 1, 128), "f")
    y = np.pad(x, (64, 512))
    spans = []
    for i in range(0, len(x), 512):
        p, state = vad.run(
            None,
            dict(
                input=y[None, i : i + 576],
                state=state,
                sr=np.array(16000, dtype="int64"),
            ),
        )
        if p.item() < 0.38:
            continue
        t = i / 16000
        if spans and t - spans[-1][1] < 0.22:
            spans[-1][1] = t + 0.032
        else:
            spans.append([t, t + 0.032])
    return spans


pcm = ["-f", "f32le", "-ar", "48000", "-ac", "1"]


@app.post("/load")
def load():
    import json

    payload = (
        Path("sample.wav").read_bytes()
        if request.args.get("demo")
        else request.get_data()
    )
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(payload)
    del payload
    try:
        raw = ff(
            b"",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "wav,mp3,mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,flac,ogg,aac,aiff,asf,avi,amr",
            "-i",
            f.name,
            "-vn",
            *(["-t", str(SECONDS + 1), "-threads", "1"] if HOSTED else []),
            *pcm
        )
    except subprocess.CalledProcessError:
        abort(422)
    finally:
        import os

        os.unlink(f.name)
    x = np.frombuffer(raw, "<f4")
    if HOSTED and len(x) > SECONDS * 48000:
        abort(413)
    if not len(x):
        abort(422)
    z = studio.denoise(np.pad(x, (0, 4800)))[: len(x)]
    spans = studio.refine(z, analyze(z.tobytes()))
    # Set active voice level independently of the lengths of pauses.
    active = (
        np.concatenate([z[round(a * 48000) : round(b * 48000)] for a, b in spans])
        if spans
        else z
    )
    gain = min(
        3.0,
        0.095 / max(1e-6, float(np.sqrt(np.mean(active**2)))),
        0.96 / max(1e-6, float(np.max(np.abs(z)))),
    )
    clean = (z * gain).astype("<f4").tobytes()
    meta = json.dumps(dict(spans=spans, retries=studio.retries(z, spans))).encode()
    return (
        len(meta).to_bytes(4, "little")
        + meta
        + raw
        + clean[: len(raw)].ljust(len(raw), b"\0"),
        200,
        {"Content-Type": "application/octet-stream"},
    )


@app.post("/export")
def export():
    fmt = "mp3" if request.args.get("mp3") else "wav"
    z = io.BytesIO()
    files = request.files.getlist("track")
    if not files:
        abort(400)
    if HOSTED and len(files) > TRACKS:
        abort(413)
    remaining = EXPORT_SECONDS * 192000
    with zipfile.ZipFile(z, "w") as out:
        for i, f in enumerate(files):
            samples = f.read()
            remaining -= len(samples)
            if HOSTED and remaining < 0:
                abort(413)
            if not samples or len(samples) % 4:
                abort(400)
            data = ff(
                samples,
                *pcm,
                "-i",
                "pipe:0",
                *(["-b:a", "192k"] if fmt == "mp3" else []),
                "-f",
                fmt
            )
            if fmt == "wav":
                data = data[:4] + (len(data) - 8).to_bytes(4, "little") + data[8:]
                k = data.index(b"data") + 4
                data = (
                    data[:k] + (len(data) - k - 4).to_bytes(4, "little") + data[k + 4 :]
                )
            if len(files) == 1:
                return data, 200, {"Content-Type": "application/octet-stream"}
            out.writestr(
                str(i + 1) + "-" + re.sub(r"[^\w. -]", "_", f.filename) + "." + fmt,
                data,
            )
    return z.getvalue(), 200, {"Content-Type": "application/zip"}


if HOSTED:
    import media

    media.register(app, job, analyze)

if __name__ == "__main__":
    app.run(port=5182)
