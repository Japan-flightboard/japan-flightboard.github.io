#!/usr/bin/env python3
"""일본 최저가 출발 전광판 — 홈 화면 아이콘 생성기.

공항 스플릿플랩 출발 전광판 테마:
  무광 차콜(#1A1D22) 바탕 + 은은한 플랩 타일·중앙 힌지선 + 앰버 LED(#FFC83D) 비행기 실루엣.

출력 (저장소 루트 기준):
  icons/icon-512.png, icons/icon-192.png, icons/apple-touch-icon.png(180), favicon.png(64)

4배 슈퍼샘플(2048px)로 그린 뒤 Lanczos로 다운샘플해 작은 크기에서도 가장자리가 깨끗하다.
"""
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
S = 4            # supersample factor
OUT = 512        # master output size
N = OUT * S      # 2048 working canvas

# Palette (index.html CSS 변수와 맞춤)
BG_EDGE = (0x13, 0x15, 0x18)
BG_CENTER = (0x24, 0x29, 0x32)
TILE_TOP = (0x2E, 0x34, 0x40)
TILE_MID_TOP = (0x27, 0x2D, 0x38)
TILE_MID_BOT = (0x24, 0x2A, 0x33)
TILE_BOT = (0x1D, 0x22, 0x2A)
AMBER_TOP = (0xFF, 0xD6, 0x5C)
AMBER_BOT = (0xFF, 0xBA, 0x2E)
AMBER = (0xFF, 0xC8, 0x3D)

# Material "flight" 24px 실루엣 (중심 x=11.5, y=12) 기반. 위쪽이 기수.
# 기수 끝은 반원 호로 부드럽게 둥글린다 (중심 (11.5, 3.5), 가로반지름 1.5, 세로반지름 1.6).
_NOSE = [
    (11.5 + 1.5 * math.cos(a), 3.5 - 1.6 * math.sin(a))
    for a in [i * math.pi / 16 for i in range(1, 16)]  # 180°→0° 사이 호
]
PLANE_PTS = [
    (21.0, 16.0), (21.0, 14.0), (13.0, 9.0), (13.0, 3.5),
    *_NOSE,
    (10.0, 3.5), (10.0, 9.0), (2.0, 14.0), (2.0, 16.0), (10.0, 13.5), (10.0, 19.0),
    (8.0, 20.5), (8.0, 22.0), (11.5, 21.0), (15.0, 22.0), (15.0, 20.5),
    (13.0, 19.0), (13.0, 13.5),
]


def vertical_gradient(stops, height):
    """stops: [(0.0, (r,g,b)), ..., (1.0, (r,g,b))] → (height, 3) float array."""
    ys = np.linspace(0.0, 1.0, height, dtype=np.float32)
    out = np.zeros((height, 3), np.float32)
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        c0 = np.array(c0, np.float32)
        c1 = np.array(c1, np.float32)
        sel = (ys >= t0) & (ys <= t1)
        if t1 == t0:
            continue
        k = ((ys[sel] - t0) / (t1 - t0))[:, None]
        out[sel] = c0[None, :] * (1 - k) + c1[None, :] * k
    return out


def rounded_mask(box, radius, size=N):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle(box, radius=radius, fill=255)
    return m


def build():
    # ------------------------------------------------------------------ background
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / (N - 1)
    cx, cy = 0.5, 0.42
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / 0.78
    t = np.clip(d, 0.0, 1.0)
    t = t * t * (3 - 2 * t)  # smoothstep
    c0 = np.array(BG_CENTER, np.float32)
    c1 = np.array(BG_EDGE, np.float32)
    rgb = c0[None, None, :] * (1 - t[..., None]) + c1[None, None, :] * t[..., None]
    rng = np.random.default_rng(20261226)
    rgb += rng.normal(0.0, 1.15, (N, N, 1)).astype(np.float32)  # 무광(매트) 그레인 + 밴딩 방지
    canvas = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    # ------------------------------------------------------------------ split-flap tile
    inset = int(0.104 * N)             # 213
    box = (inset, inset, N - inset, N - inset)
    radius = int(0.125 * N)            # 256
    tile_mask = rounded_mask(box, radius)

    # 중앙 힌지(경첩) 반원 홈 — 타일 좌우 가장자리에 파임
    notch_r = int(0.0165 * N)          # 34 (512에서 ~8.5px)
    cut = Image.new("L", (N, N), 255)
    cd = ImageDraw.Draw(cut)
    cd.ellipse((inset - notch_r, N // 2 - notch_r, inset + notch_r, N // 2 + notch_r), fill=0)
    cd.ellipse((N - inset - notch_r, N // 2 - notch_r, N - inset + notch_r, N // 2 + notch_r), fill=0)
    tile_mask = Image.fromarray((np.asarray(tile_mask, np.float32) * (np.asarray(cut, np.float32) / 255.0)).astype(np.uint8))

    # 타일: 위/아래 반쪽의 명도 차이로 플랩 질감
    tile_rows = vertical_gradient(
        [
            (0.00, TILE_TOP),
            (0.44, TILE_MID_TOP),
            (0.505, TILE_MID_BOT),
            (1.00, TILE_BOT),
        ],
        box[3] - box[1] + 1,
    )
    tile_rgb = np.zeros((N, N, 3), np.float32)
    tile_rgb[box[1]:box[3] + 1, :, :] = tile_rows[:, None, :]
    # 바깥은 무시되지만 tile_rgb가 0인 구간을 가리지 않도록 기본값을 타일 상단색으로 채움
    tile_rgb[:box[1]] = TILE_TOP
    tile_rgb[box[3] + 1:] = TILE_BOT
    tile_img = Image.fromarray(np.clip(tile_rgb, 0, 255).astype(np.uint8), "RGB")
    canvas = Image.composite(tile_img.convert("RGBA"), canvas, tile_mask)

    # 타일 테두리 베벨: 안쪽 1px 밝은 선 + 바깥쪽 어두운 림
    outer = np.asarray(tile_mask, np.float32) / 255.0
    inner_mask = rounded_mask((box[0] + 7, box[1] + 7, box[2] - 7, box[3] - 7), radius - 7)
    inner = np.asarray(inner_mask, np.float32) / 255.0
    rim = outer * (1.0 - inner)
    rim_rgba = np.zeros((N, N, 4), np.uint8)
    rim_rgba[..., :3] = (255, 255, 255)
    rim_rgba[..., 3] = np.clip(rim * 30, 0, 255).astype(np.uint8)
    canvas = Image.alpha_composite(canvas, Image.fromarray(rim_rgba, "RGBA"))

    # 바깥 어두운 그림자 림 (타일 바깥 3px)
    outer_big = np.asarray(rounded_mask((box[0] - 5, box[1] - 5, box[2] + 5, box[3] + 5), radius + 5), np.float32) / 255.0
    sh = np.clip(outer_big - outer, 0, 1)
    sh_rgba = np.zeros((N, N, 4), np.uint8)
    sh_rgba[..., :3] = (6, 7, 9)
    sh_rgba[..., 3] = np.clip(sh * 150, 0, 255).astype(np.uint8)
    canvas = Image.alpha_composite(canvas, Image.fromarray(sh_rgba, "RGBA"))

    # ------------------------------------------------------------------ hinge seam (은은한 중앙선)
    seam = Image.new("L", (N, N), 0)
    sd = ImageDraw.Draw(seam)
    gap = int(0.0042 * N)   # ±8.6px at 2048 → 512에서 ±2.1px
    sd.rectangle((inset - notch_r, N // 2 - gap, N - inset + notch_r, N // 2 + gap), fill=255)
    seam = seam.filter(ImageFilter.GaussianBlur(5.0))
    seam_np = np.asarray(seam, np.float32) / 255.0 * outer  # 타일 안쪽만
    # 아래쪽 립 하이라이트
    lip = Image.new("L", (N, N), 0)
    ImageDraw.Draw(lip).rectangle((inset + 8, N // 2 + gap + 4, N - inset - 8, N // 2 + gap + 11), fill=255)
    lip = lip.filter(ImageFilter.GaussianBlur(3.0))
    lip_np = np.asarray(lip, np.float32) / 255.0 * outer

    seam_layer = np.zeros((N, N, 4), np.uint8)
    seam_layer[..., :3] = (4, 5, 7)
    seam_layer[..., 3] = np.clip(seam_np * 230, 0, 255).astype(np.uint8)
    canvas = Image.alpha_composite(canvas, Image.fromarray(seam_layer, "RGBA"))

    lip_layer = np.zeros((N, N, 4), np.uint8)
    lip_layer[..., :3] = (120, 132, 152)
    lip_layer[..., 3] = np.clip(lip_np * 78, 0, 255).astype(np.uint8)
    canvas = Image.alpha_composite(canvas, Image.fromarray(lip_layer, "RGBA"))

    # ------------------------------------------------------------------ airplane (amber LED)
    U = 44  # 24-unit box → 1056px
    box_px = 24 * U
    pm = Image.new("L", (box_px, box_px), 0)
    pd = ImageDraw.Draw(pm)
    pts = [(x * U, y * U) for x, y in PLANE_PTS]
    pd.polygon(pts, fill=255)
    pd.line(pts + [pts[0]], fill=255, width=16, joint="curve")  # 살짝 굵게(작은 크기 가독성)
    # 회전: 기수가 위 → 오른쪽 위(45°). Pillow rotate는 반시계 양수 → -45.
    pm = pm.rotate(-45, resample=Image.BICUBIC, expand=True)
    pm = pm.crop(pm.getbbox())

    # 광학 중심(질량 중심)으로 정렬, 가장 먼 점이 안전 반경 안에 오도록 크기 결정
    arr = np.asarray(pm, np.float32) / 255.0
    ys, xs = np.nonzero(arr > 0.5)
    cy_m = ys.mean()
    cx_m = xs.mean()
    h, w = arr.shape
    # 현재 중심에서 가장 먼 픽셀 거리
    dist = np.sqrt((xs - cx_m) ** 2 + (ys - cy_m) ** 2).max()
    max_radius = 0.372 * N   # 512 기준 190.5px (adaptive icon 안전원 205px 안쪽)
    scale = max_radius / dist
    new_w, new_h = int(round(w * scale)), int(round(h * scale))
    pm_r = pm.resize((new_w, new_h), Image.LANCZOS)
    # 질량 중심 기준 배치
    px = int(round(N / 2 - cx_m * scale))
    py = int(round(N / 2 - cy_m * scale))
    plane_mask = Image.new("L", (N, N), 0)
    plane_mask.paste(pm_r, (px, py))
    # 부드럽게 한 번 더(회전/리사이즈 가장자리 정돈)
    plane_mask = plane_mask.filter(ImageFilter.GaussianBlur(0.8))

    plane_np = np.asarray(plane_mask, np.float32) / 255.0

    # 글로우 (앰버 LED 발광): 넓고 약하게 + 가깝고 진하게
    g_wide = np.asarray(plane_mask.filter(ImageFilter.GaussianBlur(46.0)), np.float32) / 255.0
    g_tight = np.asarray(plane_mask.filter(ImageFilter.GaussianBlur(13.0)), np.float32) / 255.0
    glow_a = np.clip(g_wide * 0.42 + g_tight * 0.34, 0.0, 0.72)
    glow_layer = np.zeros((N, N, 4), np.uint8)
    glow_layer[..., 0] = AMBER[0]
    glow_layer[..., 1] = AMBER[1]
    glow_layer[..., 2] = AMBER[2]
    glow_layer[..., 3] = (glow_a * 255).astype(np.uint8)
    canvas = Image.alpha_composite(canvas, Image.fromarray(glow_layer, "RGBA"))

    # 비행기 본체: 미세한 세로 그라데이션 (#FFD65C → #FFBA2E)
    y_min, y_max = int(ys.min()), int(ys.max())
    py0 = max(0, py + int(round(y_min * scale)))
    py1 = min(N - 1, py + int(round(y_max * scale)))
    grad = vertical_gradient([(0.0, AMBER_TOP), (1.0, AMBER_BOT)], max(1, py1 - py0 + 1))
    plane_rgb = np.zeros((N, N, 3), np.float32)
    plane_rgb[:] = AMBER_BOT
    plane_rgb[py0:py1 + 1, :, :] = grad[:, None, :]
    plane_img = Image.fromarray(np.clip(plane_rgb, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    canvas = Image.composite(plane_img, canvas, plane_mask)

    return canvas.convert("RGB")


def circle_preview(img, size):
    """런처 원형 마스크 미리보기"""
    m = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(m).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    m = m.resize((size, size), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), (240, 240, 240, 255))
    out.paste(img.resize((size, size), Image.LANCZOS), (0, 0), m)
    return out.convert("RGB")


def squircle_preview(img, size, radius_frac=0.22):
    m = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), radius=int(size * 4 * radius_frac), fill=255)
    m = m.resize((size, size), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), (240, 240, 240, 255))
    out.paste(img.resize((size, size), Image.LANCZOS), (0, 0), m)
    return out.convert("RGB")


def main():
    master = build()
    icons = ROOT / "icons"
    icons.mkdir(exist_ok=True)

    master.resize((512, 512), Image.LANCZOS).save(icons / "icon-512.png", optimize=True)
    master.resize((192, 192), Image.LANCZOS).save(icons / "icon-192.png", optimize=True)
    master.resize((180, 180), Image.LANCZOS).save(icons / "apple-touch-icon.png", optimize=True)
    # 64px는 1:1로 한 번 더 다듬어 선명하게
    master.resize((256, 256), Image.LANCZOS).resize((64, 64), Image.LANCZOS).save(ROOT / "favicon.png", optimize=True)

    print("written:", *(str(p.relative_to(ROOT)) for p in [
        icons / "icon-512.png", icons / "icon-192.png", icons / "apple-touch-icon.png", ROOT / "favicon.png"]))


if __name__ == "__main__":
    main()
