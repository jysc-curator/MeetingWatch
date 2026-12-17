"""Build an offline exercise from the pinned October 19 packet. Extra PDF tools are only used here."""
import argparse
import base64
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


ORIGINAL = json.loads(Path(__file__).with_name("salida_october_2026.json").read_bytes())["pdf"]["1443"]
CASES = ("original", "moved", "figure", "missing")
SENTENCE = re.compile(r"I have approved (three|four) new STR licenses, and I am processing five additional applications\.")


def digest(raw):
    return sha256(raw).hexdigest()


def locate(pages):
    """Require a single matching clerk passage, a printed footer and no competing approval count."""
    found = []
    for n, text in enumerate(pages, 1):
        if "new STR licenses" not in text:
            continue
        matches = SENTENCE.findall(text)
        footer = re.search(r"Page (\d+) of 73$", text)
        if ("City Clerk" not in text or len(matches) != 1 or text.count("new STR licenses") != 1 or not footer):
            return None
        found.append(dict(page=n, printed=int(footer[1]), quote=SENTENCE.search(text)[0],
                          approved={"three": 3, "four": 4}[matches[0]], pending=5,
                          textHash=digest(text.encode())))
    return found[0] if len(found) == 1 else None


def classify(original, candidate):
    if not candidate:
        return "missing"
    if (original["approved"], original["pending"]) != (candidate["approved"], candidate["pending"]):
        return "figure"
    if original["textHash"] == candidate["textHash"] and original["page"] != candidate["page"]:
        return "moved"
    raise ValueError("Unsupported page change. Keep the citation on hold.")


def insert(case):
    from reportlab.pdfgen.canvas import Canvas
    from pypdf import PdfReader

    out = BytesIO()
    c = Canvas(out, pagesize=(612, 792), invariant=1)
    c.setTitle("MeetingWatch practice only")
    c.setFillColorRGB(.94, .97, .96)
    c.rect(0, 0, 612, 792, fill=1, stroke=0)
    c.setFillColorRGB(.06, .27, .25)
    c.rect(0, 650, 612, 142, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(44, 740, "MEETINGWATCH   /   OFFLINE PRACTICE ONLY")
    c.setFont("Times-Roman", 28)
    c.drawString(44, 689, "Simulated replacement page")
    c.setFillColorRGB(.08, .22, .21)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(44, 582, "City Clerk   /   Licensing update")
    c.setFont("Helvetica", 14)
    lines = {
        "moved": ["A divider was inserted before the clerk's report.", "The original page follows this one."],
        "figure": ["I have approved four new STR licenses, and I am processing", "five additional applications."],
        "missing": ["The licensing update is absent from this test copy.", "The earlier figure cannot be verified here."],
    }
    for i, line in enumerate(lines[case]):
        c.drawString(44, 536-24*i, line)
    c.setFillColorRGB(.51, .24, .07)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(44, 410, "Fictional example. Do not cite as a city record.")
    if case != "moved":
        c.drawRightString(570, 42, "Page 67 of 73")
    c.save()
    return PdfReader(out).pages[0]


def build(source, folder):
    from pypdf import PdfReader, PdfWriter

    raw = source.read_bytes()
    if digest(raw) != ORIGINAL:
        raise ValueError("Use the verified October 19 capture, file 1443.")
    pages = PdfReader(BytesIO(raw)).pages
    samples = {}
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "exercise.pdf"
        for case in CASES:
            if case == "original":
                path.write_bytes(raw)
            else:
                writer = PdfWriter()
                for n, page in enumerate(pages, 1):
                    if n == 60:
                        writer.add_page(insert(case))
                        if case != "moved":
                            continue
                    writer.add_page(page)
                writer.write(path)
            # Reopen each serialized copy and search every page, without trusting the insertion position.
            saved = PdfReader(BytesIO(path.read_bytes())).pages
            hit = locate([" ".join(p.extract_text().split()) for p in saved])
            if case != "original" and classify(samples["original"]["hit"], hit) != case:
                raise ValueError("Exercise did not produce the expected evidence.")
            n = hit["page"] if hit else 60
            prefix = path.with_suffix("")
            subprocess.run(["pdftoppm", "-f", str(n), "-l", str(n), "-singlefile", "-scale-to", "1650",
                            "-png", str(path), str(prefix)], check=True, timeout=45)
            image = prefix.with_suffix(".png").read_bytes()
            samples[case] = dict(pdf=digest(path.read_bytes()), pages=len(saved), hit=hit,
                                 image=base64.b64encode(image).decode("ascii"), imageHash=digest(image))
            print(case, "PDF page", n, "of", len(saved), "matched" if hit else "no evidence", flush=True)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "evidence.json").write_text(json.dumps(samples, sort_keys=True, separators=(",", ":")), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    build(args.source, args.folder)
