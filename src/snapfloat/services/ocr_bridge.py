"""Run with the isolated Naiwa OCR interpreter. One detector per image, not per tile."""

import json
import sys


def read_tile(engine, photo, image, enhanced):
    # The island's prepare() adds 16 pixels of replicated border on each side.
    prepared = photo.prepare(image, enhanced)
    scale_y = image.shape[0] / (prepared.shape[0] - 32)
    output = engine(prepared, box_thresh=0.42 if enhanced else 0.5)
    lines = []
    if output.txts:
        for box, text, score in zip(output.boxes, output.txts, output.scores):
            text = text.strip()
            if not text or (len(text) == 1 and score < 0.75):
                continue
            x, y = box.mean(axis=0)
            height = max(1, float(photo.np.linalg.norm(box[0] - box[3])) * scale_y)
            lines.append(((float(y) - 16) * scale_y, float(x), height, text, float(score)))
    count = sum(len(line[3]) for line in lines)
    quality = sum(len(t) * s for _, _, _, t, s in lines) / max(1, count)
    return lines, quality


def recognize(engine, photo, image, enhanced):
    lines, quality = read_tile(engine, photo, image, enhanced)
    if not enhanced and quality < 0.88:
        retry, score = read_tile(engine, photo, image, True)
        if score > quality and len(retry) >= 0.7 * len(lines):
            lines, enhanced = retry, True
    return {"lines": lines, "enhanced": enhanced}


def main():
    # Import first to install the engine's network-denying audit hook and local model paths.
    import photo_ocr as photo

    engine = photo.detector()
    stream = sys.stdin.buffer
    for header in stream:
        size, enhanced = map(int, header.split())
        data = stream.read(size)
        if len(data) != size:
            raise EOFError("Incomplete PNG")
        image = photo.cv2.imdecode(photo.np.frombuffer(data, photo.np.uint8), photo.cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("Unreadable PNG")
        result = recognize(engine, photo, image, bool(enhanced))
        sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False).encode("utf-8") + b"\n")
        sys.stdout.buffer.flush()
        del data, image, result


if __name__ == "__main__":
    main()
