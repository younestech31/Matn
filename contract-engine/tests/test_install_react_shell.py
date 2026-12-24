"""Guard the Linux source installer against silently shipping only the Vanilla shell."""
from pathlib import Path


def test_linux_installer_builds_react_and_keeps_vanilla_fallback() -> None:
    installer = Path(__file__).resolve().parents[1] / "installer" / "install.sh"
    source = installer.read_text(encoding="utf-8")

    required = (
        "npm ci --no-audit --no-fund",
        "npm run build:ui",
        'build_web.py" --with-react-shell',
        "react-shell.html",
        "desktop_runtime/web/dist/react-shell.html",
        "desktop_runtime/web/dist/index.html",
        "NODE_MAJOR",
        "mktemp -d",
    )
    missing = [token for token in required if token not in source]
    assert not missing, "Linux installer does not prepare both production shells: " + ", ".join(missing)
