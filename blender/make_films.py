# ------------------------------------------------------------
#  TRASHFORMERS - turns the Blender pictures into the short films of the login page
#  Every film picture has the normal picture on top and two depth maps of half the size below it:
#  left a sharp one (cuts out the bin, so that the big words stand behind it),
#  right a soft one (moves near and far things apart when the mouse moves).
#
#  blender -b --factory-startup --python make_films.py -- ngo 4k films
# ------------------------------------------------------------
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
from between import between

HERE = os.path.dirname(os.path.abspath(__file__))
# size: 2k (2560 x 1440) or hd (1920 x 1080). part: pack0, pack1, pack2 (a third of the pictures each) or films
ROLE, SIZE, PART = sys.argv[sys.argv.index("--") + 1:]
FRAMES = os.path.join(HERE, "frames_" + SIZE)
SRC = os.path.join(FRAMES, ROLE)
PACK = os.path.join(FRAMES, ROLE + "_packed")
OUT = os.path.join(HERE, "films_" + SIZE)              # pack_all.ps1 puts them into static/film when all are ready
OPEN, LAST = 60, 156
NEAR, FAR = 2.6, 16.0
W, H = (2560, 1440) if SIZE == "2k" else (1920, 1080)
DW, DH = W // 2, H // 2
SW, SH = 128, 72                                       # the soft map is made small and then made bigger
os.makedirs(PACK, exist_ok=True)
os.makedirs(OUT, exist_ok=True)
scene = bpy.context.scene


def pixels(path):
    img = bpy.data.images.load(path)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    bpy.data.images.remove(img)
    return a.reshape(h, w, 4)


def save(a, path, kind="PNG"):
    h, w = a.shape[:2]
    img = bpy.data.images.new("x", w, h)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(a.astype(np.float32).ravel())
    img.filepath_raw, img.file_format = path, kind
    img.save(quality=88) if kind == "JPEG" else img.save()
    bpy.data.images.remove(img)


def blur(a, n):
    k = np.ones(n) / n
    a = np.apply_along_axis(lambda r: np.convolve(np.pad(r, n // 2, "edge"), k, "valid"), 0, a)
    return np.apply_along_axis(lambda r: np.convolve(np.pad(r, n // 2, "edge"), k, "valid"), 1, a)


def bigger(a):
    """The small soft map in half the size of the picture, with smooth steps between the points"""
    y, x = np.linspace(0, SH - 1, DH), np.linspace(0, SW - 1, DW)
    a = np.array([np.interp(x, np.arange(SW), row) for row in a])
    y0 = np.minimum(y.astype(int), SH - 2)
    t = (y - y0)[:, None]
    return a[y0] * (1 - t) + a[y0 + 1] * t


# The films show 48 pictures a second. Blender made 12 or 24 of them, the others are calculated:
# when the camera goes around the bin by moving the points in 3D (between.py), while the bin opens by mixing two pictures.
STEPS = 2 * LAST + 1                                    # number of film pictures; picture n shows time n / 2
made = [f for f in range(LAST + 1) if os.path.exists(os.path.join(SRC, f"f_{f:04d}.png"))]
kept = {}


def rendered(f):
    """Blender picture and its distances (the last two are kept, because neighbours need the same ones)"""
    if f not in kept:
        while len(kept) > 1:
            kept.pop(next(iter(kept)))
        kept[f] = pixels(os.path.join(SRC, f"f_{f:04d}.png"))[..., :3], pixels(os.path.join(SRC, f"z_{f:04d}_depth.exr"))[..., 0]
    return kept[f]


if PART.startswith("pack"):
    third = int(PART[4:])
    for n in range(STEPS * third // 3, STEPS * (third + 1) // 3):
        target = os.path.join(PACK, f"p_{n:04d}.png")
        if os.path.exists(target):
            continue
        f = n / 2
        before, after = max(k for k in made if k <= f), min(k for k in made if k >= f)
        assert after - before <= 2, "picture missing"
        if before == after:
            pic, z = rendered(before)
        elif before < OPEN:
            (pa, za), (pb, zb), t = rendered(before), rendered(after), (f - before) / (after - before)
            pic, z = pa * (1 - t) + pb * t, za if t < .5 else zb
        else:
            pic, z = between(*rendered(before), before, *rendered(after), after, f)
        h, w = z.shape
        whole = np.clip((1 / np.clip(z, NEAR, FAR) - 1 / FAR) / (1 / NEAR - 1 / FAR), 0, 1)
        sharp = (whole[::2, ::2] + whole[1::2, ::2] + whole[::2, 1::2] + whole[1::2, 1::2]) / 4
        d = whole[(np.arange(SH) * h // SH)][:, (np.arange(SW) * w // SW)]
        for ax in (0, 1):                               # near things a little wider: cleaner edges
            d = np.maximum.reduce([np.roll(d, s, ax) for s in (-1, 0, 1)])
        d = bigger(blur(d, 5))
        page = np.ones((h + DH, w, 4), np.float32)
        page[DH:, :, :3] = pic                          # row 0 is the bottom
        page[:DH, :DW, :3] = sharp[..., None]
        page[:DH, DW:, :3] = d[..., None]
        save(page, target)
        if f in (0, OPEN):
            save(page[DH:], os.path.join(OUT, "start.jpg" if f == 0 else f"{ROLE}.jpg"), "JPEG")

if PART != "films":
    sys.exit()
r = scene.render
r.resolution_x, r.resolution_y, r.resolution_percentage, r.fps = W, H + DH, 100, 48
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
r.image_settings.media_type = "VIDEO"
r.image_settings.file_format = "FFMPEG"
ff = r.ffmpeg
ff.format, ff.codec, ff.constant_rate_factor, ff.gopsize, ff.ffmpeg_preset, ff.audio_codec = "MPEG4", "H264", "HIGH", 8, "GOOD", "NONE"
editor = scene.sequence_editor_create()
for part, order in (("open", range(0, 2 * OPEN + 1)), ("idle", [*range(2 * OPEN, STEPS), *range(STEPS - 2, 2 * OPEN, -1)]), ("close", range(2 * OPEN, -1, -1))):
    for s in list(editor.strips):
        editor.strips.remove(s)
    names = [f"p_{n:04d}.png" for n in order]
    strip = editor.strips.new_image("film", os.path.join(PACK, names[0]), 1, 1, fit_method="ORIGINAL")
    for n in names[1:]:
        strip.elements.append(n)
    try:
        strip.frame_final_duration = len(names)
    except AttributeError:
        strip.duration = len(names)
    scene.frame_start, scene.frame_end = 1, len(names)
    r.filepath = os.path.join(OUT, f"{ROLE}_{part}.mp4")
    bpy.ops.render.render(animation=True)
    print("FILM", r.filepath, os.path.getsize(r.filepath) // 1024, "KB")
