"""Generate all textures for the avatar from the reference photo + procedural detail."""
import math, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

D = sys.argv[1] if len(sys.argv) > 1 else '.'
rng = np.random.default_rng(11)


def fft_gauss(arr, sigma):
    n0, n1 = arr.shape
    ky = np.fft.fftfreq(n0)[:, None]; kx = np.fft.fftfreq(n1)[None, :]
    g = np.exp(-2 * np.pi ** 2 * sigma ** 2 * (kx ** 2 + ky ** 2))
    return np.real(np.fft.ifft2(np.fft.fft2(arr) * g))


def pnoise(n, sigma, seed):
    r = np.random.default_rng(seed).standard_normal((n, n))
    o = fft_gauss(r, sigma)
    return (o - o.mean()) / (o.std() + 1e-9)


def blobs(n, count, sigma, seed, amp_rng=(0.5, 1.0)):
    r = np.random.default_rng(seed)
    a = np.zeros((n, n))
    ys = r.integers(0, n, count); xs = r.integers(0, n, count)
    np.add.at(a, (ys, xs), r.uniform(*amp_rng, count))
    o = fft_gauss(a, sigma)
    return o / (o.max() + 1e-9)


def h2n(h, strength):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5
    nx = -dx * strength; ny = dy * strength; nz = np.ones_like(h)
    l = np.sqrt(nx ** 2 + ny ** 2 + nz ** 2)
    n = np.stack([nx / l, ny / l, nz / l], -1)
    return Image.fromarray(((n * 0.5 + 0.5) * 255).clip(0, 255).astype(np.uint8))


def save(img, name, q=92):
    img.convert('RGB').save(f'{D}/{name}', quality=q)


# ---------------------------------------------------------------- photo
photo = Image.open(f'{D}/face_lvl.png').convert('RGB')          # 400x400, eyes levelled
P = np.asarray(photo).astype(np.float32) / 255.0
# skin tone sampled on forehead + cheeks
samp = np.concatenate([P[105:135, 150:250].reshape(-1, 3), P[230:260, 95:140].reshape(-1, 3)])
skin = np.median(samp, 0); skin = skin * 0.88 + skin.mean() * 0.12
print('skin rgb', (skin * 255).round())
kurta = np.median(np.asarray(Image.open(f'{D}/photo.jpg').convert('RGB'))[700:900, 300:700].reshape(-1, 3), 0) / 255.0
print('kurta rgb', (kurta * 255).round())

# ---------------------------------------------------------------- skin tile (2.5 cm, seamless)
N = 1024
pores = blobs(N, 2600, 1.6, 1)
fine = pnoise(N, 1.2, 2)
cells = pnoise(N, 10, 3)
lines = fft_gauss(np.random.default_rng(4).standard_normal((N, N)), 1.0)
lines = np.abs(np.sin(np.cumsum(lines, 1) * 0.02))  # faint micro-wrinkle streaks
h = -1.6 * pores + 0.18 * fine + 0.35 * cells - 0.15 * lines
save(h2n(h, 2.2), 'skin_normal.jpg')
mott = pnoise(N, 60, 5) * 0.6; mott2 = pnoise(N, 8, 6)
base = skin[None, None, :] * (1 + 0.05 * mott[..., None] + 0.025 * mott2[..., None])
base[..., 0] *= 1 + 0.025 * pnoise(N, 30, 7)     # subtle redness variation
base *= (1 - 0.10 * pores)[..., None]
skin_tile = np.clip(base, 0, 1)
save(Image.fromarray((skin_tile * 255).astype(np.uint8)), 'skin_albedo.jpg')

# ---------------------------------------------------------------- face atlas (photo projection)
A = 2048
up = photo.resize((A, A), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=2))
U = np.asarray(up).astype(np.float32) / 255.0
poly = [(72, 92), (150, 78), (240, 78), (272, 100), (286, 180), (284, 268), (262, 330), (222, 360),
        (182, 364), (122, 322), (80, 262), (64, 180)]
m = Image.new('L', (400, 400), 0); ImageDraw.Draw(m).polygon(poly, fill=255)
M = np.asarray(m.resize((A, A), Image.BILINEAR)).astype(np.float32) / 255.0
lum = U.mean(-1)
M *= np.clip((lum - 0.10) / 0.08, 0, 1)            # drop dark background
M *= np.clip((0.93 - lum) / 0.06, 0, 1)            # drop lens glare
M = np.asarray(Image.fromarray((M * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(14))).astype(np.float32) / 255.0
tile = np.tile(skin_tile, (2, 2, 1))
# match photo brightness to the tile (photo is flash-lit)
atlas = U * M[..., None] + tile * (1 - M[..., None])
save(Image.fromarray((np.clip(atlas, 0, 1) * 255).astype(np.uint8)), 'face_albedo.jpg', 94)
Image.fromarray((M * 255).astype(np.uint8)).save(f'{D}/face_mask.png')

# ---------------------------------------------------------------- fabric (4 cm tile)
x = np.arange(N)[None, :].repeat(N, 0).astype(np.float32); y = x.T
p = 7.0
wx = np.sin(2 * np.pi * x / p); wy = np.sin(2 * np.pi * y / p)
chk = np.sign(np.sin(np.pi * x / p) * np.sin(np.pi * y / p))
hw = 0.5 * (np.abs(wx) * (chk > 0) + np.abs(wy) * (chk <= 0)) + 0.25 * pnoise(N, 2, 8) + 0.4 * pnoise(N, 40, 9)
save(h2n(hw, 1.4), 'fabric_normal.jpg')
fab = kurta[None, None, :] * (0.92 + 0.10 * hw[..., None] / (np.abs(hw).max()) + 0.05 * pnoise(N, 3, 10)[..., None])
save(Image.fromarray((np.clip(fab, 0, 1) * 255).astype(np.uint8)), 'fabric_albedo.jpg')

# ---------------------------------------------------------------- hair strand colour (u = strand variation, v = root->tip)
H = 256
u = rng.random(H)
dark = np.array([0.018, 0.014, 0.012]); brown = np.array([0.085, 0.052, 0.032])
cols = dark[None] * (1 - u[:, None] ** 3) + brown[None] * u[:, None] ** 3
v = np.linspace(0, 1, H)[:, None, None]
hair = cols[None, :, :] * (0.85 + 0.35 * v) * (1 + 0.25 * pnoise(H, 1, 12)[..., None])
save(Image.fromarray((np.clip(hair, 0, 1) * 255).astype(np.uint8)), 'hair_albedo.jpg')

# ---------------------------------------------------------------- scalp (u tiles around head, v = height for the fade)
S = 512
dots = blobs(S, 9000, 0.7, 13)
vv = np.linspace(1, 0, S)[:, None]                 # image row 0 = v 1 (top)
fade = np.clip((vv - 0.03) / 0.5, 0, 1)
cover = np.clip(fade * 0.8 + dots * 1.2 * np.clip(vv / 0.15, 0, 1), 0, 1)
scalp = skin[None, None, :] * 0.8 * (1 - cover[..., None]) + dark[None, None, :] * cover[..., None]
save(Image.fromarray((np.clip(scalp, 0, 1) * 255).astype(np.uint8)), 'scalp_albedo.jpg')

# ---------------------------------------------------------------- eye (equirect, pole = gaze direction)
EW, EH = 1024, 512
uu = np.linspace(0, 1, EW)[None, :]; vv = np.linspace(1, 0, EH)[:, None]
th = (1 - vv) * np.pi                               # polar angle from the front pole
sclera = np.array([0.93, 0.90, 0.86])
veins = np.clip(pnoise(EW, 3, 14)[:EH] * 0.5 + 0.2, 0, 1) * np.clip((th - 0.7) / 0.8, 0, 1)
eye = np.ones((EH, EW, 3)) * sclera
eye = eye * (1 - 0.25 * veins[..., None]) + np.array([0.75, 0.25, 0.22]) * 0.25 * veins[..., None]
fib = pnoise(EW, 1.5, 15)[:EH]
fibers = np.sin(uu * 2 * np.pi * 90 + fib * 2.0) * 0.5 + 0.5
iris_c = np.array([0.20, 0.10, 0.04]) * (0.75 + 0.45 * fibers[..., None])
iris_c = iris_c * (1 + 0.6 * np.exp(-((th - 0.27) / 0.05) ** 2))[..., None]       # collarette
iris_c *= (1 - 0.7 * np.clip((th - 0.43) / 0.09, 0, 1))[..., None]                 # limbal ring
a_iris = np.clip((0.53 - th) / 0.025, 0, 1)[..., None]
eye = eye * (1 - a_iris) + iris_c * a_iris
a_pup = np.clip((0.175 - th) / 0.015, 0, 1)[..., None]
eye = eye * (1 - a_pup) + np.array([0.01, 0.01, 0.01]) * a_pup
save(Image.fromarray((np.clip(eye, 0, 1) * 255).astype(np.uint8)), 'eye_albedo.jpg', 95)
np.save(f'{D}/colors.npy', np.concatenate([skin, kurta]))
print('textures ok')
