from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader


def extract_pdf_text(pdf_path: Path, out_path: Path) -> int:
    reader = PdfReader(str(pdf_path))
    page_count = len(reader.pages)

    with out_path.open("w", encoding="utf-8", errors="replace") as f:
        for i, page in enumerate(reader.pages, start=1):
            f.write(f"\n\n===== PAGE {i} / {page_count} =====\n\n")
            try:
                f.write(page.extract_text() or "")
            except Exception as e:  # pragma: no cover
                f.write(f"[EXTRACTION_ERROR: {type(e).__name__}: {e}]\n")

    return page_count


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    pdf_path = root / "AI_Gaming_Projet.pdf"
    out_path = root / "AI_Gaming_Projet.extracted.txt"

    if not pdf_path.exists():
        raise SystemExit(f"PDF not found: {pdf_path}")

    pages = extract_pdf_text(pdf_path, out_path)
    print(f"OK: extracted {pages} pages to {out_path}")


if __name__ == "__main__":
    main()
