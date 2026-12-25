import sherpa_onnx as s
import numpy as np

model = s.OfflineSpeechDenoiser(
    s.OfflineSpeechDenoiserConfig(
        model=s.OfflineSpeechDenoiserModelConfig(
            dpdfnet=s.OfflineSpeechDenoiserDpdfNetModelConfig(model="studio.onnx")
        )
    )
)


def denoise(x):
    return np.asarray(model.run(x, 48000).samples, dtype="f")


def features(x):
    frames = x[: len(x) // 960 * 960].reshape(-1, 960)
    mag = (
        np.abs(np.fft.rfft(frames * np.hanning(960)))[:, :160]
        .reshape(len(frames), 32, 5)
        .mean(2)
    )
    f = np.log(mag + 0.003)
    f -= f.mean(1, keepdims=True)
    return f / np.maximum(np.linalg.norm(f, axis=1, keepdims=True), 0.001)


def refine(z, spans):
    frames = np.pad(z, (0, (-len(z)) % 480)).reshape(-1, 480)
    rms = np.sqrt(np.mean(frames**2, axis=1))
    out = []
    for i, (a, b) in enumerate(spans):
        lo = max(0, round(100 * a) - 15, round(100 * spans[i - 1][1]) if i else 0)
        hi = min(
            len(rms),
            round(100 * b) + 9,
            round(100 * spans[i + 1][0]) if i + 1 < len(spans) else len(rms),
        )
        v = rms[lo:hi]
        if not len(v):
            continue
        active = np.flatnonzero(v > min(0.016, v.max() * 0.045))
        if len(active):
            out.append(
                [
                    (lo + int(active[0])) / 100,
                    min(len(z) / 48000, (lo + int(active[-1]) + 1) / 100),
                ]
            )
    return out


def retries(z, spans):
    result = []
    for (a, b), (c, d) in zip(spans, spans[1:]):
        if not (0.32 <= b - a <= 1.25 and 0.3 < c - b < 3 and d - c > b - a + 0.45):
            continue
        n = int(min(0.6, b - a - 0.05) * 50)
        x = features(z[round(a * 48000) : round(a * 48000) + 960 * n])
        y = features(z[round(c * 48000) : round(c * 48000) + 960 * (n + 8)])
        score = similarity(x, y)
        if score > 0.43:
            result.append([a, b])
    return result


def similarity(x, y):
    center = np.vstack((x, y)).mean(0)

    def norm(t):
        t = t - center
        return t / np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 0.001)

    sim = norm(x) @ norm(y).T
    cost = np.full((len(x) + 1, len(y) + 1), 1e4)
    cost[0, :4] = 0
    for i, row in enumerate(sim, 1):
        for j, v in enumerate(row, 1):
            if abs(i - j) < 9:
                cost[i, j] = (
                    1
                    - v
                    + min(
                        cost[i - 1, j - 1], cost[i - 1, j] + 0.05, cost[i, j - 1] + 0.05
                    )
                )
    return 1 - cost[-1, len(x) // 2 :].min() / len(x)
