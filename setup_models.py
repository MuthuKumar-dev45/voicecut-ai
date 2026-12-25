"""Download the two model files and verify the bytes used in development."""

from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

models = {
    "studio.onnx": (
        "https://github.com/k2-fsa/sherpa-onnx/releases/download/speech-enhancement-models/dpdfnet2_48khz_hr.onnx",
        "0b399f8a58dc4d70d8cd97541f5c39869406145193b957d00a03b66070944928",
    ),
    "vad.onnx": (
        "https://raw.githubusercontent.com/snakers4/silero-vad/446da2ad95fc90d67a3b12e12ea3f5410b9b3ec4/src/silero_vad/data/silero_vad.onnx",
        "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31",
    ),
}
for name, (url, digest) in models.items():
    path = Path(__file__).with_name(name)
    if path.exists() and sha256(path.read_bytes()).hexdigest() == digest:
        print(name, "verified")
        continue
    with urlopen(url, timeout=120) as response:
        content = response.read()
    if sha256(content).hexdigest() != digest:
        raise ValueError(f"Unexpected checksum for {name}")
    path.write_bytes(content)
    print(name, "installed")
