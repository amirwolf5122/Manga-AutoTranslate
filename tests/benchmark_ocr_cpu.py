"""Measure full CPU text extraction on original pages, without translation."""
import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lang", choices=["en", "zh", "ja", "ko"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--warmup", type=Path)
    parser.add_argument("--require-ar", action="store_true")
    args = parser.parse_args()
    pages = sorted(
        (p for p in args.directory.iterdir() if p.suffix.lower() in
         {".jpg", ".jpeg", ".png", ".webp", ".bmp"}),
        key=lambda p: [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", p.name)])
    if not pages:
        parser.error("No images found")
    import manga as m

    translator = m.MangaTranslator(
        "", provider="ollama", device_pref="cpu", fake_translate=True,
        font_path=str(ROOT / "fonts/Gandom.ttf"), ocr_langs=[args.lang], max_workers=2)
    translator._ocr_img_parallel = True
    engine = translator.ocr.engine
    if args.require_ar and not isinstance(engine, m._Ov2ArOcrEngine):
        raise RuntimeError("The AR engine did not load. Check the dependencies and CPU settings.")
    if args.warmup:
        warm = translator._imread_any(str(args.warmup))
        if warm is None:
            parser.error("Unreadable warmup image")
        translator.extract_regions_phase(warm)
        if isinstance(engine, m._Ov2ArOcrEngine):
            engine._local.lines = {}
    with args.output.open("x", encoding="utf-8") as dst:
        for path in pages:
            page = translator._imread_any(str(path))
            if page is None:
                raise ValueError(f"Unable to read {path.name}")
            start = time.perf_counter()
            regions, _, _ = translator.extract_regions_phase(page)
            elapsed = time.perf_counter() - start
            record = dict(page=path.name, language=args.lang,
                          engine=type(engine).__name__, seconds=round(elapsed, 3),
                          regions=[dict(text=r.source_text, rect=list(map(int, r.rect)))
                                   for r in regions])
            print(json.dumps(record, ensure_ascii=False), file=dst, flush=True)
            print(f"{path.name}  {len(regions)} regions  {elapsed:.3f}s", flush=True)


if __name__ == "__main__":
    run()
