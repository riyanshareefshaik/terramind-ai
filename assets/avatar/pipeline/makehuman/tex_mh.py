"""4K PBR skin set in MakeHuman UV space: albedo (recoloured + facial hair + scalp fade), normal (pores), roughness."""
import sys, math
import numpy as np
from PIL import Image, ImageFilter

D, OUTD = sys.argv[1], sys.argv[2]
G = np.load(f'{D}/geo.npz')
V, N, T, TUV = G['V'], G['N'], G['T'], G['TUV']
eyeL, eyeR = G['eyeL'], G['eyeR']
S = 2048                      # position-map resolution (upsampled later)
R = 4096                      # output resolution


def fft_gauss(a, s):
    ky = np.fft.fftfreq(a.shape[0])[:, None]; kx = np.fft.fftfreq(a.shape[1])[None, :]
    return np.real(np.fft.ifft2(np.fft.fft2(a) * np.exp(-2 * np.pi ** 2 * s ** 2 * (kx ** 2 + ky ** 2))))


def pnoise(n, s, seed):
    o = fft_gauss(np.random.default_rng(seed).standard_normal((n, n)), s); return (o - o.mean()) / o.std()


def blobs(n, count, s, seed):
    r = np.random.default_rng(seed); a = np.zeros((n, n))
    np.add.at(a, (r.integers(0, n, count), r.integers(0, n, count)), r.uniform(0.4, 1, count))
    o = fft_gauss(a, s); return o / o.max()


# ------------------------------------------------ rasterise UV -> position / normal map
PM = np.full((S, S, 3), np.nan, np.float32); NM = np.zeros((S, S, 3), np.float32); FM = np.zeros((S, S, 3), np.float32)
FL = G['FL']
uvp = TUV * np.array([S, S]); uvp[..., 1] = S - uvp[..., 1]
for t in range(len(T)):
    a, b, c = uvp[t]
    x0, x1 = int(max(0, np.floor(min(a[0], b[0], c[0])))), int(min(S - 1, np.ceil(max(a[0], b[0], c[0]))))
    y0, y1 = int(max(0, np.floor(min(a[1], b[1], c[1])))), int(min(S - 1, np.ceil(max(a[1], b[1], c[1]))))
    if x1 < x0 or y1 < y0: continue
    xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
    den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
    if abs(den) < 1e-12: continue
    w0 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / den
    w1 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / den
    w2 = 1 - w0 - w1
    m = (w0 >= -0.02) & (w1 >= -0.02) & (w2 >= -0.02)
    if not m.any(): continue
    ia, ib, ic = T[t]
    P = w0[..., None] * V[ia] + w1[..., None] * V[ib] + w2[..., None] * V[ic]
    Nn = w0[..., None] * N[ia] + w1[..., None] * N[ib] + w2[..., None] * N[ic]
    yy, xx = np.nonzero(m)
    PM[y0 + yy, x0 + xx] = P[yy, xx]; NM[y0 + yy, x0 + xx] = Nn[yy, xx]
    Fv = w0[..., None] * FL[ia] + w1[..., None] * FL[ib] + w2[..., None] * FL[ic]; FM[y0 + yy, x0 + xx] = Fv[yy, xx]
valid = ~np.isnan(PM[..., 0])
print('coverage', valid.mean())
X, Y, Z = [np.nan_to_num(PM[..., i], nan=-9) for i in range(3)]
ec = (eyeL + eyeR) / 2                         # eye midpoint
# head-local coordinates (metres): x right(+ = char left), y forward(+ = front), z up from eye line
hx, hy, hz = X - ec[0], -(Y - ec[1]), Z - ec[2]
head = valid & (Z > ec[2] - 0.20) & (np.abs(X) < 0.11)


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


# ------------------------------------------------ albedo: recolour MakeHuman skin to the user's tone
src = Image.open(f'{D}/mh_skin_diffuse.png').convert('RGB')
alb = np.asarray(src.resize((S, S), Image.LANCZOS)).astype(np.float32) / 255


def to_lab(rgb):
    lin = np.where(rgb > 0.04045, ((rgb + 0.055) / 1.055) ** 2.4, rgb / 12.92)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = lin @ M.T / np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def from_lab(lab):
    fy = (lab[..., 0] + 16) / 116; fx = fy + lab[..., 1] / 500; fz = fy - lab[..., 2] / 200
    f = np.stack([fx, fy, fz], -1)
    xyz = np.where(f ** 3 > 0.008856, f ** 3, (f - 16 / 116) / 7.787) * np.array([0.9505, 1.0, 1.089])
    M = np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]])
    lin = np.clip(xyz @ M.T, 0, 1)
    return np.where(lin > 0.0031308, 1.055 * lin ** (1 / 2.4) - 0.055, 12.92 * lin)


lab = to_lab(alb)
TARGET = to_lab(np.array([[[176, 122, 92]]]) / 255.0)[0, 0]           # medium-brown South Asian albedo
ref = np.median(lab[valid & (hz < -0.02) & (hz > -0.06) & (np.abs(hx) > 0.03) & (np.abs(hx) < 0.06) & (hy > 0)], 0)
print('ref lab', ref, 'target', TARGET)
lab2 = lab.copy()
lab2[..., 0] = TARGET[0] + (lab[..., 0] - ref[0]) * 1.05
lab2[..., 1] = TARGET[1] + (lab[..., 1] - ref[1]) * 1.15
lab2[..., 2] = TARGET[2] + (lab[..., 2] - ref[2]) * 1.0
lipm = np.asarray(Image.fromarray((np.clip(FM[..., 2], 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(4))).astype(np.float32)[..., None] / 255
lip_t = TARGET[1:] * np.array([0.85, 0.75])
lab2[..., 1:] = lab2[..., 1:] * (1 - 0.65 * lipm) + lip_t * 0.65 * lipm
lab2[..., :1] = lab2[..., :1] - 9 * lipm
alb2 = from_lab(lab2)

# ------------------------------------------------ facial-hair density (procedural template x photo darkness)
front = hy > -0.07
must = front & (hz < -0.040) & (hz > -0.068) & (np.abs(hx) < 0.032) & (hy > 0.06)
must_w = must * ss(0.034, 0.024, np.abs(hx)) * ss(-0.072, -0.062, hz) * ss(-0.036, -0.046, hz)
chin = front & (np.abs(hx) < 0.03) & (hz < -0.085) & (hz > -0.13)
jaw = (hz < -0.04) & (hz > -0.14) & (np.abs(hx) < 0.075) & (hy > -0.06)
cheek_line = ss(-0.035, -0.055, hz - 0.25 * np.abs(hx))                 # upper beard boundary slopes up to the ears
must_w = must_w * 1.4
dens = 0.16 * jaw * ss(-0.045, -0.065, hz - 0.25 * np.abs(hx)) + 0.40 * chin * ss(0.032, 0.018, np.abs(hx)) + 0.85 * must_w
dens += 0.25 * ((hz < -0.02) & (hz > -0.06) & (np.abs(hx) > 0.062) & (np.abs(hx) < 0.075) & (hy > -0.05))   # sideburn link
# photo modulation: darker stubble where the photo shows it (near side mirrored)
try:
    ph = np.asarray(Image.open(f'{D}/face_lvl.png').convert('L')).astype(np.float32) / 255
    YAW, PITCH = math.radians(22), math.radians(20)
    px_, py_, pz_ = -np.abs(hx), hy, hz        # mirror onto the visible (character-right) side
    # rotate head: yaw about z then pitch about x (photo looks slightly up at the face)
    x1 = px_ * math.cos(YAW) + py_ * math.sin(YAW); y1 = -px_ * math.sin(YAW) + py_ * math.cos(YAW)
    z1 = pz_ * math.cos(PITCH) + y1 * math.sin(PITCH)
    eL = np.array([-0.0307, 0.0, 0.0]); eR = np.array([0.0307, 0.0, 0.0])
    def pr(x, y, z):
        xr = x * math.cos(YAW) + y * math.sin(YAW); yr = -x * math.sin(YAW) + y * math.cos(YAW); zr = z * math.cos(PITCH) + yr * math.sin(PITCH)
        return complex(xr, -zr)
    zl, zr = pr(*eL), pr(*eR); IL, IR = complex(150, 170), complex(247, 170)
    A_ = (IR - IL) / (zr - zl); B_ = IL - A_ * zl
    w = A_ * (x1 + 1j * -z1) + B_
    ix = np.clip(w.real.astype(int), 0, 399); iy = np.clip(w.imag.astype(int), 0, 399)
    lum = ph[iy, ix]
    local = np.asarray(Image.fromarray((ph * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(14))).astype(np.float32) / 255
    dark = np.clip((local[iy, ix] - lum) / 0.12 + 0.3, 0, 1.4)
    dens = dens * (0.55 + 0.6 * dark)
except FileNotFoundError:
    pass
dens = np.clip(dens * head, 0, 1)
dens = np.asarray(Image.fromarray((dens * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2))).astype(np.float32) / 255

# ------------------------------------------------ scalp: hairline + skin fade (scalp tint under the hair cards)
az = np.arctan2(hx, hy)                                    # 0 = front
HL_A = [0, 0.6, 1.0, 1.25, 1.42, 1.55, 1.9, 2.3, math.pi]
HL_Z = [0.072, 0.064, 0.050, 0.035, -0.025, 0.030, 0.025, -0.045, -0.060]
hl = np.interp(np.abs(az), HL_A, HL_Z)
earm = np.asarray(Image.fromarray((np.clip(FM[..., 1], 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(9))) > 20
scalp = head & (FM[..., 0] > 0.3) & ~earm
above = hz - hl
top = ss(0.035, 0.065, hz) * ss(0.075, 0.060, np.abs(hx))         # long hair zone on top
blur = lambda a, r: np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r))).astype(np.float32) / 255
sc_s = blur(scalp, 5) / np.maximum(blur(valid, 5), 1e-3) * valid      # normalised: no darkening at UV-island borders
sc_s = np.clip(sc_s, 0, 1) * ss(-0.075, -0.030, np.nan_to_num(hz, nan=-1))  # soft nape taper
fade = np.clip(sc_s * (0.55 + 0.45 * ss(-0.06, 0.03, hz) + top), 0, 1) * head
np.save(f'{OUTD}/scalp_mask.npy', fade.astype(np.float16))
np.save(f'{OUTD}/beard_density.npy', dens.astype(np.float16))

# ------------------------------------------------ fill the gutters between UV islands (no seams under bilinear/mip sampling)
def dilate(a, mask, it=24):
    a = np.nan_to_num(a.astype(np.float32)); m = mask.astype(np.float32)
    for _ in range(it):
        acc = np.zeros_like(a); cnt = np.zeros_like(m)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            mm = np.roll(np.roll(m, dy, 0), dx, 1); aa = np.roll(np.roll(a, dy, 0), dx, 1)
            acc += aa * (mm[..., None] if a.ndim == 3 else mm); cnt += mm
        new = (m == 0) & (cnt > 0)
        a[new] = (acc[new] / (cnt[new][..., None] if a.ndim == 3 else cnt[new]))
        m = np.maximum(m, new.astype(np.float32))
    return a
alb2 = dilate(np.clip(alb2, 0, 1), valid)
dens = dilate(dens, valid); fade = dilate(fade, valid)

# ------------------------------------------------ upsample + detail
up = lambda a: np.asarray(Image.fromarray(a).resize((R, R), Image.BICUBIC))
albR = up((np.clip(alb2, 0, 1) * 255).astype(np.uint8)).astype(np.float32) / 255
densR = up((dens * 255).astype(np.uint8)).astype(np.float32) / 255
fadeR = up((fade * 255).astype(np.uint8)).astype(np.float32) / 255
foll = blobs(R, 900000, 0.9, 21)                               # follicle / stubble dots
hairc = np.array([0.045, 0.032, 0.026])
stub = np.clip(densR * (0.55 + 0.9 * foll), 0, 1)[..., None]
albR = albR * (1 - 0.50 * stub) + hairc * 0.50 * stub
fd = np.clip(fadeR * (0.55 + 0.8 * foll), 0, 1)[..., None]
albR = albR * (1 - 0.85 * fd) + np.array([0.030, 0.024, 0.021]) * 0.85 * fd
# under the long top hair the scalp reads as dense dark roots (no brown band between forehead and pompadour)
topm = dilate(np.clip(sc_s * top * 1.8, 0, 1), valid)
topR = up((topm * 255).astype(np.uint8)).astype(np.float32)[..., None] / 255
albR = albR * (1 - 0.93 * topR) + np.array([0.026, 0.021, 0.019]) * 0.93 * topR
mott = pnoise(R // 4, 6, 22); mott = np.asarray(Image.fromarray(((mott * 0.15 + 0.5) * 255).clip(0, 255).astype(np.uint8)).resize((R, R), Image.BICUBIC)).astype(np.float32) / 255 - 0.5
albR *= (1 + 0.05 * mott)[..., None]
Image.fromarray((np.clip(albR, 0, 1) * 255).astype(np.uint8)).save(f'{OUTD}/skin_albedo_4k.jpg', quality=93)

# normal: pores + fine lines + follicles (OpenGL / glTF convention)
pores = blobs(R, 2200000, 0.9, 23)
fine = pnoise(R, 1.0, 24)
h = -1.0 * pores + 0.25 * fine - 0.6 * foll * densR + 0.15 * pnoise(R, 6, 25)
gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5; gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5
st = 1.6
n = np.stack([-gx * st, gy * st, np.ones_like(h)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
Image.fromarray(((n * 0.5 + 0.5) * 255).astype(np.uint8)).save(f'{OUTD}/skin_normal_4k.png', optimize=True)

# roughness (glTF metallicRoughness: G = roughness, B = metallic)
rough = np.full((S, S), 0.52, np.float32)
tz = head & front & (((np.abs(hx) < 0.022) & (hz > -0.045) & (hz < 0.06)) | ((hz > 0.02) & (hz < 0.07) & (np.abs(hx) < 0.05)))
rough -= 0.12 * ss(0.5, 1.0, tz.astype(np.float32))
lips = FM[..., 2] > 0.5
rough -= 0.07 * lips
rough = np.asarray(Image.fromarray((rough * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(6)))
roughR = up(rough).astype(np.float32) / 255 + 0.10 * pores - 0.04 * fine.clip(-1, 1) + 0.15 * densR + 0.15 * fadeR
mr = np.zeros((R, R, 3), np.uint8); mr[..., 1] = (np.clip(roughR, 0.2, 0.9) * 255).astype(np.uint8)
Image.fromarray(mr).save(f'{OUTD}/skin_roughness_4k.png', optimize=True)
print('done')
