"""Regression tests for frontend asset paths.

The app is served by FastAPI with ``frontend/`` as the effective document root,
but the same pages are also previewed with static servers (VS Code Live Server).
A leading ``/`` in an asset reference only works with the FastAPI mount, so the
portal pages and the modules they import must stay document-relative.
"""
from __future__ import annotations

import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
PORTAL_PAGES = sorted((FRONTEND / "portal").glob("*.html"))
PAGE_MODULES = sorted((FRONTEND / "portal" / "js" / "pages").glob("*.js"))
HTML_REF = re.compile(r'(?:href|src)\s*=\s*"([^"]+)"')
JS_IMPORT = re.compile(r'(?:from|import)\s+["\']([^"\']+)["\']')
REMOTE = ("http://", "https://", "//", "data:", "#", "mailto:")


def _refs(path: Path, pattern: re.Pattern[str]) -> list[str]:
    return [ref for ref in pattern.findall(path.read_text(encoding="utf-8"))
            if not ref.startswith(REMOTE)]


def _resolve(ref: str, base: Path) -> Path:
    # An SVG <use href="icons.svg#symbol"> addresses a symbol inside the file;
    # the fragment is not part of the path that has to exist on disk.
    return (base / ref.split("#", 1)[0].split("?", 1)[0]).resolve()


def test_portal_pages_assets_resolve_relative_to_the_page() -> None:
    assert len(PORTAL_PAGES) >= 9, "every portal page should be covered"

    for page in PORTAL_PAGES:
        refs = _refs(page, HTML_REF)
        assert refs, f"{page.name} should reference local assets"

        for ref in refs:
            assert not ref.startswith("/"), (
                f"root-relative asset breaks static preview: {ref} ({page.name})"
            )
            assert _resolve(ref, page.parent).exists(), (
                f"missing asset: {ref} ({page.name})"
            )


def test_portal_module_graph_imports_resolve_without_document_root() -> None:
    seen: set[Path] = set()
    pending = list(PAGE_MODULES)
    assert pending, "expected at least one portal page module"

    while pending:
        module = pending.pop()
        if module in seen:
            continue
        seen.add(module)

        for ref in _refs(module, JS_IMPORT):
            assert not ref.startswith("/"), (
                f"root-relative import breaks static preview: {ref} ({module.name})"
            )
            target = _resolve(ref, module.parent)
            assert target.exists(), f"missing module: {ref} ({module.name})"
            if target.suffix == ".js":
                pending.append(target)

        # Inline SVG <use> URLs are also resolved from the page, not the module.
        assert not re.search(r'["\']/shared/', module.read_text(encoding="utf-8")), (
            f"document-root-absolute /shared URL in {module.name}"
        )

    assert (FRONTEND / "shared" / "js" / "dom.js") in seen
