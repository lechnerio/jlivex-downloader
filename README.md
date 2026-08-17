# teemo-ct

Downloads CT/X-ray images of Teemo from the JiveX web viewer (pix.vet-roentgen.at).

## Usage

```
python main.py
```

Prompts for:

- **Link** — an image URL copied from the viewer (the session token in it expires, so use a fresh one)
- **Folder name** — images are saved to `images/<folder name>/`

Everything else is automatic: WW/WC (contrast) are taken from the URL as-is, quality is forced to `q=100` (the server delivers lossless 512x512 PNG, its native resolution), and the script fetches slices starting at `img=1` until the server answers with error 500, which marks the end of the series.

Files are saved as `images/<folder>/<img>-<ww>-<wc>.png`. Already existing files are skipped, so an aborted run can simply be rerun to continue.

`fetch_images.py` holds the shared fetch logic and a CLI variant (`--probe` tests which URL parameters the server honors).
