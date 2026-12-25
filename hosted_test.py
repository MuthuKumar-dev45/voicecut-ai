"""Hosted mode regression tests with a disposable password."""

import io
import os
import secrets
import subprocess

password = secrets.token_urlsafe(32)
os.environ.update(VOICECUT_HOSTED="1", VOICECUT_PASSWORD=password)
from server import app, job, UPLOAD

app.testing = True
client = app.test_client()
auth = ("voicecut", password)
headers = {"X-Voicecut": "1"}


def upload(data):
    return client.post("/load", data=data, auth=auth, headers=headers).status_code


assert client.get("/healthz").status_code == 200
for path in ("/", "/load", "/export"):
    method = client.get if path == "/" else client.post
    assert method(path).status_code == 401
assert client.get("/", auth=("voicecut", "wrong")).status_code == 401
assert b"Hosted session" in client.get("/", auth=auth).data
assert client.post("/load", auth=auth).status_code == 403
assert upload(b"x" * (UPLOAD + 1)) == 413
with job:
    assert upload(b"test") == 429
long_audio = subprocess.check_output(
    [
        "ffmpeg",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "anullsrc=r=8000:cl=mono",
        "-t",
        "62",
        "-f",
        "wav",
        "pipe:1",
    ]
)
assert upload(long_audio) == 413
assert (
    client.post(
        "/export",
        auth=auth,
        headers=headers,
        data={"track": [(io.BytesIO(b"1234"), "track") for _ in range(6)]},
    ).status_code
    == 413
)
print("Hosted checks passed")
