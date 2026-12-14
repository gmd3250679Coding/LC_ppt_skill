"""In-process visual checks for the Inspur skill. Only Pillow is required."""
from math import exp, hypot, log, isfinite
from statistics import fmean

from PIL import Image, ImageChops

VISUAL_WEIGHTS = {"contrast": 15, "harmony": 10, "colorfulness": 5, "entropy": 5}


def linear(x):
    x /= 255
    return 255 * (x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4)


def tail_mean(hist, count):
    remaining = count
    total = 0
    for value, n in enumerate(hist):
        used = min(n, remaining)
        total += value * used
        remaining -= used
        if not remaining:
            break
    return total / count / 255


def contrasts(rgb, boxes):
    """Measure the brightest and darkest deciles within each actual text rectangle."""
    if not isinstance(boxes, list) or not boxes:
        raise ValueError("须标注实际文字框，不能用整页网格代替文字对比度")
    luminance = rgb.point(linear).convert("L", (.2126, .7152, .0722, 0))
    for box in boxes:
        if not (isinstance(box, list) and len(box) == 4
                and all(type(n) in (int, float) and isfinite(n) for n in box)
                and 0 <= box[0] < box[2] <= 1000 and 0 <= box[1] < box[3] <= 1000):
            raise ValueError("每个文字框须为 [左, 上, 右, 下]，取值 0–1000")
        x, y, r, b = (round(v * length / 1000) for v, length in zip(box, rgb.size * 2))
        if min(r - x, b - y) < 2:
            raise ValueError("文字框太小")
        hist = luminance.crop((x, y, r, b)).histogram()
        count = max(1, sum(hist) // 10)
        dark = tail_mean(hist, count)
        light = 1 - tail_mean(reversed(hist), count)
        yield max(0., min(1., log((light + .05) / (dark + .05), 21)))


def palette(rgb):
    """Opponent-channel colorfulness and saturation-weighted hue spread."""
    # Area sampling limits work independently of the generation model's resolution.
    sample = rgb.copy()
    sample.thumbnail((384, 384), Image.Resampling.BOX)
    n = sample.width * sample.height
    sx = sy = xx = yy = 0.
    for count, (r, g, b) in sample.getcolors(n):
        x, y = r - g, (r + g) / 2 - b
        sx += x * count
        sy += y * count
        xx += x * x * count
        yy += y * y * count
    mean = hypot(sx, sy) / n
    richness = max(0., (xx + yy) / n - mean ** 2) ** .5 + .3 * mean
    hues = [0] * 180
    for count, (h, s, _) in sample.convert("HSV").getcolors(n):
        hues[round(h * 180 / 255) % 180] += count * s
    mass = sum(hues)
    if not mass:
        return richness, 0.
    # Find the best contiguous half-wheel or two opposing 94-degree sectors.
    # Integrate distances on a 2-degree histogram instead of a pixel-angle matrix.
    active = [(i, weight / mass) for i, weight in enumerate(hues) if weight]
    def loss(center, period, radius):
        return sum(w * max(0, abs((h - center + period // 2) % period - period // 2)
                           * 2 - radius) for h, w in active)
    spread = min(min(loss(i, 180, 90) for i in range(180)),
                 min(loss(i, 90, 47) for i in range(90)))
    return richness, spread


def complexity(rgb):
    """Mean Shannon entropy of three successive grayscale detail bands, in bits."""
    band = rgb.convert("L")
    band.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
    entropies = []
    for _ in range(3):
        coarse = band.reduce(2)
        detail = ImageChops.difference(band, coarse.resize(band.size, Image.Resampling.BILINEAR))
        entropies.append(detail.entropy())
        band = coarse
    return fmean(entropies)


def on_white(source):
    """Use the same canvas for measurements and HTML previews."""
    if "A" not in source.getbands() and "transparency" not in source.info:
        return source.convert("RGB")
    rgba = source.convert("RGBA")
    rgb = Image.new("RGB", source.size, "white")
    rgb.paste(rgba, mask=rgba.getchannel("A"))
    return rgb


def measure(image, boxes):
    """Boxes use the same normalized coordinates for model images and PDF proofs."""
    with Image.open(image) as source:
        if min(source.size) < 128:
            raise ValueError("图片分辨率不足")
        rgb = on_white(source)
    values = list(contrasts(rgb, boxes))
    richness, spread = palette(rgb)
    return {"contrast": fmean(values), "contrast_min": min(values),
            "weakest_box": boxes[values.index(min(values))],
            "harmony": spread, "colorfulness": richness,
            "entropy": complexity(rgb)}, list(rgb.size)


def visual_scores(raw):
    def target(key, center, scale):
        return 100 * exp(-.5 * ((raw[key] - center) / scale) ** 2)
    return {"contrast": 100 * raw["contrast"], "harmony": target("harmony", 0, 1),
            "colorfulness": target("colorfulness", 26, 40), "entropy": target("entropy", 2, 1.5)}


def proof_score(image, boxes):
    raw, size = measure(image, boxes)
    subs = visual_scores(raw)
    total = sum(subs[k] * v for k, v in VISUAL_WEIGHTS.items()) / sum(VISUAL_WEIGHTS.values())
    return {"raw": raw, "size": size, "subscores": subs, "score": round(total, 4)}
