"""Check local Markdown links and image targets without network access."""

import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

_LINK = re.compile(r'\]\(([^()]+)\)|\b(?:src|srcset)="([^"]+)"')
_HEADING = re.compile(r"^#{1,6} (.+)$", re.MULTILINE)


def anchors(path: Path) -> set[str]:
    return {
        re.sub(r"[^\w -]", "", title.casefold()).replace(" ", "-")
        for title in _HEADING.findall(path.read_text(encoding="utf-8"))
    }


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    documents = [*root.glob("*.md"), *(root / "docs").glob("*.md")]
    broken: list[str] = []
    for path in documents:
        for markdown, html in _LINK.findall(path.read_text(encoding="utf-8")):
            link = urlsplit(markdown or html)
            if link.scheme or link.netloc:
                continue
            target = path.parent / unquote(link.path) if link.path else path
            if not target.exists() or (
                link.fragment
                and target.suffix == ".md"
                and unquote(link.fragment) not in anchors(target)
            ):
                broken.append(f"{path.relative_to(root)}: {markdown or html}")
    if broken:
        raise SystemExit("Broken documentation links:\n" + "\n".join(broken))
    print(f"Checked local links in {len(documents)} Markdown files.")


if __name__ == "__main__":
    main()
