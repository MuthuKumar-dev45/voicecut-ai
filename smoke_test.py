import io
import json
import zipfile
from server import app

app.testing = True
with app.test_client() as client:

    def post(route, **options):
        result = client.post(route, base_url="http://127.0.0.1:5182", **options)
        assert result.status_code == 200
        return result.data

    data = post("/load?demo=1")
    offset = 4 + int.from_bytes(data[:4], "little")
    assert len(json.loads(data[4:offset])["spans"]) > 1
    size = (len(data) - offset) // 2
    original, enhanced = data[offset : offset + size], data[offset + size :]
    assert len(original) == len(enhanced) and original != enhanced
    wav = post("/export", data={"track": (io.BytesIO(enhanced), "voice")})
    assert wav.startswith(b"RIFF")
    batch = post(
        "/export?mp3=1",
        data={"track": [(io.BytesIO(x), "take") for x in (original, enhanced)]},
    )
    with zipfile.ZipFile(io.BytesIO(batch)) as archive:
        assert archive.namelist() == ["1-take.mp3", "2-take.mp3"]
        assert archive.testzip() is None
print("Demo processing, WAV and batch MP3 export passed.")
