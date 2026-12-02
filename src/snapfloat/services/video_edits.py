"""Compile source-time edits into a single FFmpeg video/audio timeline."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Edit:
    kind: str
    start: float
    end: float
    speed: int = 1
    box: tuple[int, int, int, int] | None = None


def render_arguments(source: Path, output: Path, duration: float, edits: list[Edit],
                     audio: bool) -> list[str]:
    """Later speed and crop choices win. All regions use original frame coordinates."""
    cuts = {0.0, duration}
    for edit in edits:
        if not 0 <= edit.start < edit.end <= duration:
            raise ValueError("选区必须在原视频范围内，且结束时间须晚于开始时间。")
        cuts.update((edit.start, edit.end))
    graph = []
    video = "0:v:0"
    for i, edit in enumerate(edits):
        if edit.kind != "mask":
            continue
        x, y, w, h = edit.box
        graph.extend([f"[{video}]split[b{i}][s{i}]",
                      f"[s{i}]crop={w}:{h}:{x}:{y},scale={max(1,w//16)}:{max(1,h//16)},"
                      f"scale={w}:{h}:flags=neighbor[m{i}]",
                      f"[b{i}][m{i}]overlay={x}:{y}:enable='gte(t,{edit.start})*lt(t,{edit.end})'[v{i}]"])
        video = f"v{i}"
    crop = next((e.box for e in reversed(edits) if e.kind == "crop"), None)
    if crop:
        x, y, w, h = crop
        graph.append(f"[{video}]crop={w}:{h}:{x}:{y}[cropped]")
        video = "cropped"
    spans = []
    boundaries = sorted(cuts)
    for a, b in zip(boundaries, boundaries[1:]):
        active = [e for e in edits if e.start <= a and b <= e.end]
        if any(e.kind == "delete" for e in active):
            continue
        speed = next((e.speed for e in reversed(active) if e.kind == "speed"), 1)
        spans.append((a, b, speed, any(e.kind == "mute" for e in active)))
    if not spans:
        raise ValueError("当前操作会删除整段视频，请撤销或缩短删除区间。")
    count = len(spans)
    graph.append(f"[{video}]split={count}" + "".join(f"[in{i}]" for i in range(count)))
    links = []
    for i, (a, b, speed, mute) in enumerate(spans):
        graph.append(f"[in{i}]trim=start={a}:end={b},setpts=(PTS-STARTPTS)/{speed},setsar=1[out{i}]")
        links.append(f"[out{i}]")
        if audio:
            graph.append(f"[0:a:0]atrim=start={a}:end={b},asetpts=PTS-STARTPTS,"
                         f"atempo={speed},volume={int(not mute)}[audio{i}]")
            links.append(f"[audio{i}]")
    graph.append("".join(links) + f"concat=n={count}:v=1:a={int(audio)}[v]" + ("[a]" if audio else ""))
    return ["-nostdin", "-v", "error", "-n", "-i", str(source), "-filter_complex",
            ";".join(graph), "-map", "[v]", *(["-map", "[a]", "-c:a", "aac"] if audio else []),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast",
            "-movflags", "+faststart", str(output)]
