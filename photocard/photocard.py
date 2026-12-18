#!/usr/bin/env python3
"""Legt eine Standortkarte im Dark-Map-Design über ein Foto.

Beispiel:
  python3 photocard/photocard.py foto.jpg --title "KIEL – KÖLN" \
      --subtitle "DFB-Pokal" --note "Unterwegs seit 13:00 Uhr" --accent "#ED1C24"

Der Standort kommt aus den EXIF-Daten des Fotos, oder per --lat/--lon.
"""
import argparse, io, math, sys, urllib.request
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps

FONT_DIR = "/usr/share/fonts/opentype/inter/"
MONO = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf"
TILE_URL = "https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png"
UA = "photocard/1.0"


def font(name, size):
    path = MONO if name == "mono" else FONT_DIR + name + ".otf"
    return ImageFont.truetype(path, size)


def exif_info(img):
    ex = img.getexif()
    gps = ex.get_ifd(0x8825)
    lat = lon = None
    if gps and 2 in gps and 4 in gps:
        def deg(v):
            d, m, s = (float(x) for x in v)
            return d + m / 60 + s / 3600
        lat = deg(gps[2]) * (-1 if gps.get(1) == "S" else 1)
        lon = deg(gps[4]) * (-1 if gps.get(3) == "W" else 1)
    when = ex.get_ifd(0x8769).get(36867) or ex.get(306)
    try:
        when = datetime.strptime(when, "%Y:%m:%d %H:%M:%S")
    except Exception:
        when = None
    return lat, lon, when


def tile_xy(lat, lon, z):
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def render_map(lat, lon, size, zoom=16):
    """Karte mit Mittelpunkt lat/lon, size x size Pixel. Fällt bei Netzfehler auf ein Raster zurück."""
    T = 512  # @2x-Kacheln
    cx, cy = tile_xy(lat, lon, zoom)
    canvas = Image.new("RGB", (size, size), (16, 18, 24))
    x0 = cx * T - size / 2
    y0 = cy * T - size / 2
    ok = True
    for tx in range(int(x0 // T), int((x0 + size) // T) + 1):
        for ty in range(int(y0 // T), int((y0 + size) // T) + 1):
            try:
                req = urllib.request.Request(TILE_URL.format(z=zoom, x=tx, y=ty), headers={"User-Agent": UA})
                tile = Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=15).read())).convert("RGB")
                canvas.paste(tile, (round(tx * T - x0), round(ty * T - y0)))
            except Exception as e:
                ok = False
                err = e
    if not ok:
        print(f"WARNUNG: Kartenkacheln nicht ladbar ({err}); zeichne Platzhalter-Raster.", file=sys.stderr)
        d = ImageDraw.Draw(canvas)
        for i in range(0, size, size // 8):
            d.line([(i, 0), (i, size)], fill=(34, 38, 48), width=2)
            d.line([(0, i), (size, i)], fill=(34, 38, 48), width=2)
    return canvas


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def fmt_coord(lat, lon):
    return f"{abs(lat):.5f}° {'N' if lat >= 0 else 'S'}   {abs(lon):.5f}° {'E' if lon >= 0 else 'W'}"


def haversine_km(a, b, c, d):
    p1, p2 = math.radians(a), math.radians(c)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def fit_text(draw, text, fname, max_w, start, minimum=28):
    s = start
    while s > minimum and draw.textlength(text, font=font(fname, s)) > max_w:
        s -= 2
    return font(fname, s)


def build(args):
    img = ImageOps.exif_transpose(Image.open(args.photo))
    lat, lon, when = exif_info(Image.open(args.photo))
    if args.lat is not None and args.lon is not None:
        lat, lon = args.lat, args.lon
    if lat is None:
        sys.exit("Kein Standort im Foto gefunden. Bitte --lat und --lon angeben.")
    when = datetime.strptime(args.time, "%d.%m.%Y %H:%M") if args.time else when

    img = img.convert("RGB")
    W = 1440
    img = img.resize((W, round(img.height * W / img.width)), Image.LANCZOS)
    H = img.height
    accent = hex_rgb(args.accent)

    # Verlauf am unteren Rand
    scrim_h = int(min(H * 0.62, 760))
    grad = Image.new("L", (1, scrim_h))
    for y in range(scrim_h):
        grad.putpixel((0, y), int(235 * (y / scrim_h) ** 1.6))
    grad = grad.resize((W, scrim_h))
    black = Image.new("RGB", (W, scrim_h), (6, 7, 10))
    img.paste(black, (0, H - scrim_h), grad)

    # Karten-Inset
    pad = 56
    msize = 460
    mp = render_map(lat, lon, msize, args.zoom)
    # Marker mit Ringen
    ov = Image.new("RGBA", (msize, msize), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    c = msize // 2
    for r, a in ((150, 28), (95, 55), (48, 110)):
        od.ellipse([c - r, c - r, c + r, c + r], fill=accent + (a,))
    od.ellipse([c - 17, c - 17, c + 17, c + 17], fill=(255, 255, 255, 255))
    od.ellipse([c - 11, c - 11, c + 11, c + 11], fill=accent + (255,))
    mp = Image.alpha_composite(mp.convert("RGBA"), ov)
    mask = Image.new("L", (msize, msize), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, msize - 1, msize - 1], radius=44, fill=255)
    mx, my = pad, H - pad - msize
    # Schatten + Rahmen
    shadow = Image.new("RGBA", (msize + 80, msize + 80), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([40, 40, msize + 40, msize + 40], radius=44, fill=(0, 0, 0, 170))
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    img = img.convert("RGBA")
    img.alpha_composite(shadow, (mx - 40, my - 30))
    border = Image.new("RGBA", (msize + 12, msize + 12), (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle([0, 0, msize + 11, msize + 11], radius=50, fill=accent + (255,))
    img.alpha_composite(border, (mx - 6, my - 6))
    img.paste(mp.convert("RGB"), (mx, my), mask)

    d = ImageDraw.Draw(img)
    tx = mx + msize + 52
    tw = W - tx - pad
    base = my + msize  # Unterkante auf Höhe der Karte

    # Datum/Uhrzeit-Zeile
    meta = []
    if when:
        meta.append(when.strftime("%d.%m.%Y · %H:%M Uhr"))
    meta_text = "  |  ".join(meta)

    y = my
    # Chip (Untertitel)
    if args.subtitle:
        f = font("Inter-Bold", 30)
        label = args.subtitle.upper()
        w = d.textlength(label, font=f)
        d.rounded_rectangle([tx, y, tx + w + 44, y + 54], radius=27, fill=accent)
        d.text((tx + 22, y + 27), label, font=f, fill=(255, 255, 255), anchor="lm")
        y += 54 + 26
    # Titel
    tf = fit_text(d, args.title, "InterDisplay-Black", tw, 120, 52)
    d.text((tx, y), args.title, font=tf, fill=(255, 255, 255))
    y += tf.size + 20
    # Notiz
    if args.note:
        nf = fit_text(d, args.note, "Inter-SemiBold", tw, 42, 26)
        d.text((tx, y), args.note, font=nf, fill=(236, 238, 244))
        y += nf.size + 14
    # Route zum fernen Ziel
    if args.dest:
        dlat, dlon = args.dest_lat, args.dest_lon
        km = haversine_km(lat, lon, dlat, dlon)
        ry = y + 70
        x1, x2 = tx + 14, tx + tw - 14
        for xx in range(x1 + 22, x2 - 22, 26):
            d.ellipse([xx - 4, ry - 4, xx + 4, ry + 4], fill=(255, 255, 255))
        d.ellipse([x1 - 14, ry - 14, x1 + 14, ry + 14], fill=accent, outline=(255, 255, 255), width=4)
        d.ellipse([x2 - 14, ry - 14, x2 + 14, ry + 14], outline=(255, 255, 255), width=4)
        lf = font("Inter-Bold", 26)
        d.text((x1 - 14, ry + 28), "HIER", font=lf, fill=(255, 255, 255))
        d.text((x2 + 14, ry + 28), args.dest.upper(), font=lf, fill=(255, 255, 255), anchor="ra")
        d.text(((x1 + x2) // 2, ry - 24), f"~ {round(km, -1):.0f} km", font=lf, fill=(190, 195, 208), anchor="ms")
    # Begrüßung oben links
    if args.greeting:
        gf = font("InterDisplay-Black", 64)
        d.text((pad + 3, pad + 3), args.greeting, font=gf, fill=(0, 0, 0))
        d.text((pad, pad), args.greeting, font=gf, fill=(255, 255, 255))
    # Unten rechts: Koordinaten & Zeit, an Kartenunterkante ausgerichtet
    cf = fit_text(d, fmt_coord(lat, lon), "mono", tw, 30, 18)
    d.text((tx, base), fmt_coord(lat, lon), font=cf, fill=accent if sum(accent) > 200 else (255, 255, 255), anchor="ls")
    if meta_text:
        mf = font("Inter-Medium", 28)
        d.text((tx, base - cf.size - 18), meta_text, font=mf, fill=(190, 195, 208), anchor="ls")
    # Quellenangabe
    af = font("Inter-Regular", 16)
    d.text((W - pad, H - 20), "© OpenStreetMap-Mitwirkende © CARTO", font=af, fill=(150, 155, 168), anchor="rs")

    out = args.out or args.photo.rsplit(".", 1)[0] + "_karte.jpg"
    img.convert("RGB").save(out, quality=92)
    print("Gespeichert:", out, f"({lat:.5f}, {lon:.5f})")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("photo")
    p.add_argument("--title", default="MEIN STANDORT")
    p.add_argument("--subtitle", default="")
    p.add_argument("--note", default="")
    p.add_argument("--greeting", default="", help='Begrüßung oben im Bild, z. B. "Moin aus Kiel!"')
    p.add_argument("--dest", default="", help="fernes Ziel, z. B. Berlin")
    p.add_argument("--dest-lat", type=float, default=52.5200)
    p.add_argument("--dest-lon", type=float, default=13.4050)
    p.add_argument("--accent", default="#ED1C24", help="Akzentfarbe, z. B. Teamfarbe")
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--time", help='Aufnahmezeit "TT.MM.JJJJ HH:MM", falls nicht im Foto')
    p.add_argument("--zoom", type=int, default=16)
    p.add_argument("--out")
    build(p.parse_args())
