from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AuditResult:
    referenced_files: list[str]
    missing_files: list[str]


FILE_REF_RE = re.compile(r"(?i)([A-Za-z0-9_./-]+\.(?:py|java|tex|md|txt|bat|sh))")


def find_referenced_files(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for m in FILE_REF_RE.finditer(text):
        ref = m.group(1)
        # Normalize: strip trailing punctuation from PDF extraction artifacts
        ref = ref.strip().strip(".,;:()[]{}")
        # Only keep basename-like references (avoid giant paths)
        ref = ref.replace("\\", "/")
        if ref and ref not in seen:
            seen.add(ref)
            found.append(ref)
    return found


def audit_repo(pdf_text_path: Path, repo_root: Path) -> AuditResult:
    text = pdf_text_path.read_text(encoding="utf-8", errors="replace")
    referenced = find_referenced_files(text)

    existing_paths = {p.name for p in repo_root.rglob("*") if p.is_file()}
    # If PDF mentions "arena_bot/main.py", also consider relative paths
    existing_rel = {p.relative_to(repo_root).as_posix() for p in repo_root.rglob("*") if p.is_file()}

    missing: list[str] = []
    for ref in referenced:
        if ref in existing_paths:
            continue
        if ref in existing_rel:
            continue
        # If PDF gives just "player.py" we already checked basenames.
        # If it gives "awale_game/player.py", try stripping leading folder.
        ref2 = ref.split("/", 1)[-1]
        if ref2 in existing_paths:
            continue
        missing.append(ref)

    return AuditResult(referenced_files=referenced, missing_files=missing)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    pdf_text = root / "AI_Gaming_Projet.extracted.txt"

    if not pdf_text.exists():
        raise SystemExit(
            "Missing extracted PDF text. Run tools/extract_pdf_text.py first to generate AI_Gaming_Projet.extracted.txt"
        )

    result = audit_repo(pdf_text, root)

    print("=== PDF -> Repo referenced files ===")
    for ref in result.referenced_files:
        print(ref)

    print("\n=== Missing referenced files ===")
    if not result.missing_files:
        print("(none)")
    else:
        for ref in result.missing_files:
            print(ref)


if __name__ == "__main__":
    main()
