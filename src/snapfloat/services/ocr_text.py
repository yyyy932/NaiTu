"""Conservative geometry-based repair of radicals split by Windows Chinese OCR."""

import re


PERSON_COMPONENTS = {
    "尔": "你", "也": "他", "门": "们", "十": "什", "言": "信",
    "主": "住", "乍": "作", "故": "做", "牛": "件", "本": "体",
    "木": "休", "立": "位", "氐": "低", "白": "伯", "可": "何",
    "中": "仲", "专": "传", "寸": "付", "列": "例", "到": "倒",
    "旦": "但", "象": "像", "更": "便", "呆": "保", "子": "仔",
    "分": "份", "令": "伶", "古": "估", "用": "佣", "右": "佑",
    "左": "佐", "圭": "佳", "建": "健", "府": "俯",
}


def is_one_character(left: dict, right: dict) -> bool:
    """Require a narrow radical and a right component sharing one glyph-sized box."""
    try:
        x, y, width, height = (float(left[key]) for key in ("x", "y", "width", "height"))
        rx, ry, rw, rh = (float(right[key]) for key in ("x", "y", "width", "height"))
    except (KeyError, TypeError, ValueError):
        return False
    reference = max(height, rh)
    if reference <= 0 or width <= 0 or rw <= 0:
        return False
    gap = rx - x - width
    overlap_y = min(y + height, ry + rh) - max(y, ry)
    return (0 < rx - x and -0.15 * reference <= gap <= 0.16 * reference
            and width <= 0.48 * reference and rw <= 0.95 * reference
            and min(height, rh) >= 0.55 * reference
            and overlap_y >= 0.65 * reference
            and rx + rw - x <= 1.22 * reference)


def prepare_text(payload: dict) -> tuple[str, int]:
    """Repair only known adjacent components; keep all other recognition unchanged."""
    count = 0
    lines = []
    for line in payload.get("lines", []):
        words = line.get("words", [])
        output = []
        line_count = 0
        index = 0
        while index < len(words):
            left = words[index]
            if index + 1 < len(words):
                right = words[index + 1]
                combined = PERSON_COMPONENTS.get(right.get("text"))
                if left.get("text") == "亻" and combined and is_one_character(left, right):
                    output.append(combined)
                    line_count += 1
                    index += 2
                    continue
            output.append(str(left.get("text", "")))
            index += 1
        lines.append(" ".join(output) if line_count else str(line.get("text", "")))
        count += line_count
    text = "\n".join(lines) if lines else str(payload.get("text", ""))
    text = re.sub(r"(?<=[\u3400-\u9fff])[ \t]+(?=[\u3400-\u9fff])", "", text)
    return text, count
