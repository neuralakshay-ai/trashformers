# ------------------------------------------------------------
#  TRASHFORMERS - calculates pictures between two Blender pictures, so that the film runs smoothly.
#  The depth map says how far away every point is, and the camera path is known. So every point of the
#  picture before and the picture after can be moved to the place where the camera in between sees it.
#  Used by make_films.py. The camera path must be the same as in scene.py, pose().
# ------------------------------------------------------------
import math

import numpy as np

OPEN, IDLE = 60, 96


def ease(t, start, end):
    t = min(1, max(0, (t - start) / (end - start)))
    return t * t * t * (t * (6 * t - 15) + 10)


def camera(f):
    """Place of the camera at time f, and its three directions: right, up, forward"""
    t = min(1, f / OPEN)
    calm = (1 - math.cos(math.pi * max(0, f - OPEN) / IDLE)) / 2
    c = ease(t, 0, 1)
    angle = -.30 + .48 * c - .62 * calm
    dist = 4.35 - .36 * c + .60 * math.sin(math.pi * ease(t, .05, .95)) - .22 * calm
    place = np.array([dist * math.sin(angle), -dist * math.cos(angle), .62 + 1.26 * c - .34 * calm])
    ahead = np.array([0, 0, .66 + .60 * ease(t, .08, .72)]) - place
    ahead /= np.linalg.norm(ahead)
    right = np.cross(ahead, [0, 0, 1])
    right /= np.linalg.norm(right)
    return place.astype(np.float32), np.stack([right, np.cross(right, ahead), ahead]).astype(np.float32)


def move(z, x, y, a, b, w, h):
    """Points (x, y) with depth z seen by camera a: where does camera b see them, and how far away?"""
    lens, cx, cy = 42 / 36 * w, w * .375, h / 2
    (pa, ra), (pb, rb) = a, b
    turn, shift = rb @ ra.T, rb @ (pa - pb)
    px, py = (x + .5 - cx) / lens * z, (y + .5 - cy) / lens * z
    q = [turn[i, 0] * px + turn[i, 1] * py + turn[i, 2] * z + shift[i] for i in range(3)]
    far = np.maximum(q[2], .05)
    return q[0] / far * lens + cx - .5, q[1] / far * lens + cy - .5, far


def look(img, x, y):
    """Colours of the picture at places between the pixels"""
    h, w = img.shape[:2]
    x, y = np.clip(x, 0, w - 1.001), np.clip(y, 0, h - 1.001)
    i, j = x.astype(np.int32), y.astype(np.int32)
    u, v = (x - i), (y - j)
    if img.ndim == 3:
        u, v = u[..., None], v[..., None]
    flat, k = img.reshape(h * w, *img.shape[2:]), j * w + i
    return (flat[k] * (1 - u) + flat[k + 1] * u) * (1 - v) + (flat[k + w] * (1 - u) + flat[k + w + 1] * u) * v


def spread(z, n, pick):
    """The nearest (pick = np.minimum) or farthest point within n points around"""
    for ax in (0, 1):
        p = np.pad(z, [(n, n) if a == ax else (0, 0) for a in (0, 1)], "edge")
        z = pick.reduce([p[k:k + z.shape[0]] if ax == 0 else p[:, k:k + z.shape[1]] for k in range(2 * n + 1)])
    return z


def with_ring(z, cam, x, y):
    """The thin light ring gets its exact distance: it stands upright 1 m behind the middle of the bin"""
    h, w = z.shape
    place, turn = cam
    px, py = (x + .5 - w * .375) / (42 / 36 * w), (y + .5 - h / 2) / (42 / 36 * w)
    ray = [turn[0, i] * px + turn[1, i] * py + turn[2, i] for i in range(3)]
    far = (1 - place[1]) / ray[1]
    r = np.hypot(place[0] + far * ray[0], place[2] + far * ray[2] - 1.30)
    on = ((np.abs(r - 1.09) < .032) | (np.abs(r - 1.20) < .070)) & (z > far - .12)
    return np.where(on, far, z).astype(np.float32)


def between(pic_a, z_a, fa, pic_b, z_b, fb, f):
    """Picture and depth map at time f, from the pictures at fa and fb"""
    h, w = z_a.shape
    z_a, z_b = np.clip(z_a, .05, 200), np.clip(z_b, .05, 200)
    true_a, true_b = 1 / z_a, 1 / z_b
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    ca, cb, cm = camera(fa), camera(fb), camera(f)
    # first leave out tiny sparks and steam, then make near things a little bigger, so that their
    # blurred edge and their glow move together with them
    z_a, z_b = [with_ring(spread(spread(z, 4, np.maximum), 9, np.minimum), cam, x, y) for z, cam in ((z_a, ca), (z_b, cb))]
    # 1. depth map in between: throw all points of both pictures into it, the nearest one wins
    z = np.full(h * w, 1e9, np.float32)
    for depth, cam in ((z_a, ca), (z_b, cb)):
        tx, ty, far = move(depth, x, y, cam, cm, w, h)
        i, j = np.rint(tx).astype(np.int32), np.rint(ty).astype(np.int32)
        ok = (i >= 0) & (i < w) & (j >= 0) & (j < h)
        np.minimum.at(z, (j[ok] * w + i[ok]), far[ok])
    z = z.reshape(h, w)
    for _ in range(3):                                      # close small holes with the points around
        hole = z > 1e8
        if not hole.any():
            break
        p = np.pad(z, 1, "edge")
        z = np.where(hole, np.minimum.reduce([p[1:-1, :-2], p[1:-1, 2:], p[:-2, 1:-1], p[2:, 1:-1]]), z)
    z = np.where(z > 1e8, z_a, z)
    # 2. colours: look the point up in both pictures. A picture where something else covers the point counts less
    near = (f - fa) / (fb - fa)
    total, weight, deep = 0, 0, 0
    for pic, depth, true, cam, share in ((pic_a, z_a, true_a, ca, 1 - near), (pic_b, z_b, true_b, cb, near)):
        tx, ty, far = move(z, x, y, cm, cam, w, h)
        seen = look(depth, tx, ty)
        k = share * (np.exp(-np.abs(seen - far) / far * 25) + .002)
        k *= np.where((tx < -1) | (tx > w) | (ty < -1) | (ty > h), .001, 1)
        total, weight, deep = total + look(pic, tx, ty) * k[..., None], weight + k, deep + look(true, tx, ty) * k
    return (total / weight[..., None]).astype(np.float32), weight / deep
