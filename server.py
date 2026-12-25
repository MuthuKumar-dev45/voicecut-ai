from flask import Flask, request, send_file, abort
import studio
import numpy as np, onnxruntime as ort, subprocess, tempfile, io, zipfile, re

app = Flask(__name__, static_folder=None)
opt = ort.SessionOptions()
opt.intra_op_num_threads = 1
vad = ort.InferenceSession("vad.onnx", opt, providers=["CPUExecutionProvider"])


@app.before_request
def guard():
    if request.host != "127.0.0.1:5182" or request.headers.get(
        "Sec-Fetch-Site", "none"
    ) not in ("same-origin", "none"):
        abort(403)


@app.get("/")
def home():
    return send_file("index.html")


def ff(data, *args):
    return subprocess.run(
        ["ffmpeg", "-v", "error", *args, "pipe:1"],
        input=data,
        stdout=subprocess.PIPE,
        check=True,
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

    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(
            open("sample.wav", "rb").read()
            if request.args.get("demo")
            else request.data
        )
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
            *pcm
        )
    except subprocess.CalledProcessError:
        abort(422)
    finally:
        import os

        os.unlink(f.name)
    x = np.frombuffer(raw, "<f4")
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
    with zipfile.ZipFile(z, "w") as out:
        for i, f in enumerate(files):
            data = ff(
                f.read(),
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


if __name__ == "__main__":
    app.run(port=5182)
