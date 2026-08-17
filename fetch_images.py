import argparse
import os
import ssl
import struct
import sys
import time
import urllib.parse
import urllib.request

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

PROBE_VARIANTS = [
    ("baseline (q=100)", {}),
    ("width/height=4096", {"width": "4096", "height": "4096"}),
    ("w=4096", {"w": "4096"}),
    ("size=4096", {"size": "4096"}),
    ("res=4096", {"res": "4096"}),
    ("rows/columns=4096", {"rows": "4096", "columns": "4096"}),
    ("zoom=400", {"zoom": "400"}),
    ("scale=400", {"scale": "400"}),
    ("orig=1", {"orig": "1"}),
    ("raw=1", {"raw": "1"}),
    ("full=1", {"full": "1"}),
    ("f=png", {"f": "png"}),
    ("format=png", {"format": "png"}),
    ("contentType=image/png", {"contentType": "image/png"}),
]


def set_params(url, updates):
    parts = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    keys = {k for k, _ in query}
    for key, value in updates.items():
        if key in keys:
            query = [(k, value if k == key else v) for k, v in query]
        else:
            query.append((key, value))
    new_query = urllib.parse.urlencode(query, quote_via=urllib.parse.quote)
    return urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, parts.path, new_query, parts.fragment)
    )


def fetch(url):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, context=ctx) as resp:
        return resp.read(), resp.headers.get("Content-Type", "?")


def png_size(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n" or len(data) < 24:
        return None
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def jpeg_size(data):
    if data[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[i + 5 : i + 9])
            return width, height
        seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
        i += 2 + seg_len
    return None


def image_info(data):
    size = png_size(data)
    if size:
        return "PNG", size
    size = jpeg_size(data)
    if size:
        return "JPEG", size
    return "unknown", None


def probe(url):
    url = set_params(url, {"q": "100"})
    baseline = None
    print(f"{'variant':<24} {'bytes':>10}  {'format':<8} dimensions")
    print("-" * 60)
    for label, updates in PROBE_VARIANTS:
        try:
            data, _ = fetch(set_params(url, updates))
            fmt, dims = image_info(data)
            dims_str = f"{dims[0]}x{dims[1]}" if dims else "?"
            note = ""
            if baseline is None and label.startswith("baseline"):
                baseline = (len(data), dims)
            elif baseline and dims and baseline[1] and dims != baseline[1]:
                note = "  <-- different size!"
            print(f"{label:<24} {len(data):>10}  {fmt:<8} {dims_str}{note}")
        except Exception as exc:
            print(f"{label:<24} FAILED: {exc}")


def next_index(folder):
    highest = 0
    if os.path.isdir(folder):
        for entry in os.listdir(folder):
            stem = os.path.splitext(entry)[0]
            if stem.isdigit():
                highest = max(highest, int(stem))
    return highest + 1


def expand_range(urls, img_range):
    if not img_range:
        return urls
    if len(urls) != 1:
        sys.exit("--range works with exactly one URL")
    try:
        start, end = (int(part) for part in img_range.split("-", 1))
    except ValueError:
        sys.exit(f"--range expects START-END, got: {img_range}")
    return [set_params(urls[0], {"img": str(i)}) for i in range(start, end + 1)]


def build_grid_jobs(urls, ww_list, wc_list):
    jobs = []
    for url in urls:
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        img = query.get("img", "x")
        for ww in ww_list or [query.get("ww", "")]:
            for wc in wc_list or [query.get("wc", "")]:
                updates = {}
                if ww:
                    updates["ww"] = ww
                if wc:
                    updates["wc"] = wc
                jobs.append((set_params(url, updates), f"{img}-{ww}-{wc}.png"))
    return jobs


def save_images(name, jobs, extra_params):
    folder = os.path.join("images", name)
    os.makedirs(folder, exist_ok=True)
    n = next_index(folder)
    for i, (url, filename) in enumerate(jobs):
        if filename and os.path.exists(os.path.join(folder, filename)):
            print(f"skip {os.path.join(folder, filename)} (exists)", flush=True)
            continue
        if i:
            time.sleep(0.15)
        url = set_params(url, {"q": "100", **extra_params})
        data, content_type = fetch(url)
        fmt, dims = image_info(data)
        if filename is None:
            filename = f"{n}.png"
            n += 1
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, filename)
        if fmt == "JPEG":
            try:
                import io

                from PIL import Image

                Image.open(io.BytesIO(data)).save(path, "PNG")
                fmt = "JPEG (converted to PNG)"
            except ImportError:
                with open(path, "wb") as fh:
                    fh.write(data)
                fmt = "JPEG (saved raw - install Pillow to convert: pip install pillow)"
        else:
            with open(path, "wb") as fh:
                fh.write(data)
        dims_str = f"{dims[0]}x{dims[1]}" if dims else "unknown size"
        print(f"saved {path}  [{fmt}, {dims_str}, {len(data)} bytes, {content_type}]", flush=True)


def parse_extra(pairs):
    extra = {}
    for pair in pairs or []:
        if "=" not in pair:
            sys.exit(f"--param expects key=value, got: {pair}")
        key, value = pair.split("=", 1)
        extra[key] = value
    return extra


def main():
    parser = argparse.ArgumentParser(
        description="Fetch JiveX viewer images into images/<name>/<n>.png"
    )
    parser.add_argument("--probe", metavar="URL", help="test size parameters on a URL")
    parser.add_argument("--param", action="append", metavar="KEY=VALUE",
                        help="extra query param to set on every fetch (repeatable)")
    parser.add_argument("--range", dest="img_range", metavar="START-END",
                        help="fetch img=START..END based on a single URL (e.g. 1-600)")
    parser.add_argument("--ww", metavar="LIST",
                        help="comma-separated window widths, e.g. 250,350,550")
    parser.add_argument("--wc", metavar="LIST",
                        help="comma-separated window centers, e.g. 50,100,150")
    parser.add_argument("name", nargs="?", help="target folder name under images/")
    parser.add_argument("urls", nargs="*", help="one or more image URLs")
    args = parser.parse_args()

    if args.probe:
        probe(args.probe)
        return
    if not args.name or not args.urls:
        parser.error("usage: fetch_images.py <name> <url> [<url> ...]")
    urls = expand_range(args.urls, args.img_range)
    if args.ww or args.wc:
        ww_list = args.ww.split(",") if args.ww else []
        wc_list = args.wc.split(",") if args.wc else []
        jobs = build_grid_jobs(urls, ww_list, wc_list)
    else:
        jobs = [(url, None) for url in urls]
    save_images(args.name, jobs, parse_extra(args.param))


if __name__ == "__main__":
    main()
