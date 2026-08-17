import os
import sys
import time
import urllib.error
import urllib.parse

from fetch_images import fetch, set_params


def ask(prompt, default=None):
    suffix = f" [{default}]" if default is not None else ""
    value = input(f"{prompt}{suffix}: ").strip()
    return value if value else default


def main():
    url = ask("Link")
    if not url:
        sys.exit("no link given")
    name = ask("Folder name")
    if not name:
        sys.exit("no folder name given")

    query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    ww = query.get("ww", "url")
    wc = query.get("wc", "url")

    folder = os.path.join("images", name)
    os.makedirs(folder, exist_ok=True)
    print(f"\nfetching img=1.. with ww={ww} wc={wc} q=100 -> {folder}")
    print("stops automatically when the server returns error 500\n")

    downloaded = 0
    skipped = 0
    failures = []
    img = 1
    while True:
        filename = f"{img}-{ww}-{wc}.png"
        path = os.path.join(folder, filename)
        sys.stdout.write(f"\rimg {img} ({downloaded} downloaded, {skipped} skipped) {filename:<30}")
        sys.stdout.flush()
        if os.path.exists(path):
            skipped += 1
            img += 1
            continue
        job_url = set_params(url, {"img": str(img), "q": "100"})
        done = False
        for attempt in range(3):
            try:
                data, _ = fetch(job_url)
                with open(path, "wb") as fh:
                    fh.write(data)
                downloaded += 1
                done = True
                break
            except urllib.error.HTTPError as exc:
                if exc.code == 500:
                    print(f"\n\nserver returned 500 at img={img} - end of series")
                    print(f"finished: {downloaded} downloaded, {skipped} skipped (already existed), {len(failures)} failed")
                    for fname, error in failures:
                        print(f"  FAILED {fname}: {error}")
                    return
                if attempt == 2:
                    failures.append((filename, f"HTTP {exc.code}"))
                else:
                    time.sleep(1)
            except Exception as exc:
                if attempt == 2:
                    failures.append((filename, str(exc)))
                else:
                    time.sleep(1)
        img += 1


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\naborted - already downloaded images are kept, rerun to continue")
