import json
import os
import subprocess
import sys
from PIL import Image, ImageDraw, ImageFont

EP_DIR = sys.argv[1] if len(sys.argv) > 1 else "episodes/ep01"
MANIFEST = os.path.join(EP_DIR, "manifest.json")
OUT_DIR = os.path.join(EP_DIR, "out")
TMP_DIR = os.path.join(EP_DIR, "_tmp")
os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(TMP_DIR, exist_ok=True)

with open(MANIFEST, "r", encoding="utf-8") as f:
    manifest = json.load(f)

W, H = manifest.get("resolution", [1080, 1920])
FPS = manifest.get("fps", 30)
EP_NAME = manifest.get("episode", "ep01")


def get_font(size: int):
    for p in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/consola.ttf",
    ]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def run(cmd):
    subprocess.run(cmd, check=True)


def render_clock_plate(path: str, text: str, accent_red: bool):
    img = Image.new("RGB", (W, H), (8, 9, 11))
    d = ImageDraw.Draw(img)
    color = (201, 40, 48) if accent_red else (225, 225, 232)
    font = get_font(190)
    bb = d.textbbox((0, 0), text, font=font)
    d.text(((W - (bb[2] - bb[0])) // 2, (H - (bb[3] - bb[1])) // 2 - 40), text, fill=color, font=font)
    sub = manifest.get("title", "").upper()
    sfont = get_font(42)
    sbb = d.textbbox((0, 0), sub, font=sfont)
    d.text(((W - (sbb[2] - sbb[0])) // 2, H // 2 + 120), sub, fill=(100, 105, 115), font=sfont)
    img.save(path)


def render_composite_plate(path: str, scene: dict):
    bg_path = scene.get("bg", "")
    if bg_path and os.path.exists(bg_path):
        bg = Image.open(bg_path).convert("RGBA").resize((W, H))
    else:
        bg = Image.new("RGBA", (W, H), (12, 13, 17, 255))
        d = ImageDraw.Draw(bg)
        d.rectangle([120, 300, W - 120, H - 220], outline=(48, 52, 62), width=6)

    char_path = scene.get("char", "")
    if char_path and os.path.exists(char_path):
        ch = Image.open(char_path).convert("RGBA")
        target_h = int(H * 0.68)
        scale = target_h / ch.height
        ch = ch.resize((int(ch.width * scale), target_h), Image.Resampling.LANCZOS)
        x = (W - ch.width) // 2
        y = H - ch.height - 160
        bg.alpha_composite(ch, (x, y))

    cap = scene.get("caption")
    if cap:
        d = ImageDraw.Draw(bg)
        font = get_font(48)
        bb = d.textbbox((0, 0), cap, font=font)
        d.text(((W - (bb[2] - bb[0])) // 2, H - 180), cap, fill=(225, 225, 232), font=font)

    bg.convert("RGB").save(path)


def build_video_clips():
    clips = []
    for i, sc in enumerate(manifest.get("scenes", [])):
        dur = float(sc["duration"])
        plate = os.path.join(TMP_DIR, f"{i:02d}_{sc['id']}.png")
        clip = os.path.join(TMP_DIR, f"{i:02d}_{sc['id']}.mp4")

        if sc.get("type") == "clock":
            render_clock_plate(plate, sc.get("text", "02:17"), sc.get("accent_red", False))
        else:
            render_composite_plate(plate, sc)

        cam = sc.get("camera", "static")
        frames = max(1, int(dur * FPS))
        if cam == "push_in":
            vf = (
                f"scale={W*4}:{H*4},"
                f"zoompan=z='1+0.20*(on/{frames})':"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d={frames}:s={W}x{H}:fps={FPS},format=yuv420p"
            )
            run(["ffmpeg", "-y", "-i", plate, "-vf", vf, "-t", str(dur), "-c:v", "libx264", "-preset", "veryfast", "-an", clip])
        else:
            vf = f"scale={W}:{H},fps={FPS},format=yuv420p"
            run(["ffmpeg", "-y", "-loop", "1", "-t", str(dur), "-i", plate, "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-an", clip])
        clips.append(clip)

    concat_txt = os.path.join(TMP_DIR, "concat.txt")
    with open(concat_txt, "w") as f:
        for c in clips:
            f.write(f"file '{os.path.abspath(c)}'\n")

    raw_video = os.path.join(TMP_DIR, "video_raw.mp4")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c:v", "copy", raw_video])
    return raw_video


def mix_audio_and_mux(raw_video: str):
    inputs = ["-i", raw_video]
    filters = []
    mix_labels = []
    idx = 1

    for vo in manifest.get("vo", []):
        p = os.path.join(EP_DIR, "vo", f"{vo['id']}.mp3")
        if not os.path.exists(p):
            continue
        delay_ms = int(float(vo.get("start", 0)) * 1000)
        inputs += ["-i", p]
        lbl = f"a{idx}"
        if "radio" in vo.get("speaker", ""):
            filters.append(f"[{idx}:a]highpass=f=300,lowpass=f=3000,adelay={delay_ms}|{delay_ms}[{lbl}]")
        else:
            filters.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms}[{lbl}]")
        mix_labels.append(f"[{lbl}]")
        idx += 1

    for sfx in manifest.get("sfx", []):
        p = sfx.get("file", "")
        if not os.path.exists(p):
            continue
        delay_ms = int(float(sfx.get("start", 0)) * 1000)
        vol = float(sfx.get("volume", 1.0))
        if sfx.get("loop"):
            inputs += ["-stream_loop", "-1", "-i", p]
        else:
            inputs += ["-i", p]
        lbl = f"a{idx}"
        filters.append(f"[{idx}:a]volume={vol},adelay={delay_ms}|{delay_ms}[{lbl}]")
        mix_labels.append(f"[{lbl}]")
        idx += 1

    final_out = os.path.join(OUT_DIR, f"{EP_NAME}_final_{W}x{H}.mp4")

    if not mix_labels:
        run(["ffmpeg", "-y", "-i", raw_video, "-c:v", "copy", final_out])
        print(f"Done (video only, no audio files found): {final_out}")
        return

    filter_complex = ";".join(filters) + f";{''.join(mix_labels)}amix=inputs={len(mix_labels)}:normalize=0[aout]"
    run([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", filter_complex,
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-shortest",
        final_out,
    ])
    print(f"Done! Exported {final_out}")


if __name__ == "__main__":
    raw = build_video_clips()
    mix_audio_and_mux(raw)
