"""Tests for inline `</script` escaping and final-bytes SHA-256 CSP hashing in web/build_web.py."""
from __future__ import annotations

import base64
import hashlib
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from web.build_web import build_react_shell, escape_inline_script  # noqa: E402


class BuildWebCspTest(unittest.TestCase):
    def test_escape_inline_script_preserves_js_semantics_and_blocks_early_close(self) -> None:
        raw_js = (
            'const a = "</script>";\n'
            'const b = "</SCRIPT>";\n'
            'const c = `prefix </Script> suffix`;\n'
            'const d = 10 < 20 ? 12 / 3 : 0;\n'
            'console.log(JSON.stringify({ a, b, c, d }));\n'
        )
        escaped = escape_inline_script(raw_js)
        self.assertIsNone(re.search(r"</script", escaped, re.IGNORECASE))
        self.assertIn(r"<\/script", escaped)
        self.assertIn(r"<\/SCRIPT", escaped)
        self.assertIn(r"<\/Script", escaped)

        proc = subprocess.run(
            ["node", "-e", escaped],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            proc.stdout.strip(),
            '{"a":"</script>","b":"</SCRIPT>","c":"prefix </Script> suffix","d":4}',
        )

    def test_build_react_shell_hashes_exact_final_escaped_bytes_and_enforces_strict_csp(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = pathlib.Path(td)
            fake_js = tmp / "matn-ui.js"
            fake_css = tmp / "matn-ui.css"
            out_html = tmp / "react-shell.html"
            fake_js.write_text('globalThis.__X = "</script></SCRIPT>";\n', encoding="utf-8")
            fake_css.write_text("body { color: #10654f; }\n", encoding="utf-8")

            build_react_shell(out_path=out_html, js_path=fake_js, css_path=fake_css)
            html = out_html.read_text(encoding="utf-8")

            match = re.search(r"<script>([\s\S]*?)</script>", html)
            self.assertIsNotNone(match)
            embedded_js = match.group(1)
            self.assertIsNone(re.search(r"</script", embedded_js, re.IGNORECASE))

            expected_hash = base64.b64encode(
                hashlib.sha256(embedded_js.encode("utf-8")).digest()
            ).decode("ascii")
            csp_match = re.search(
                r'http-equiv="Content-Security-Policy"[\s\S]*?content="([^"]+)"', html
            )
            self.assertIsNotNone(csp_match)
            csp = csp_match.group(1)
            self.assertIn(f"script-src 'sha256-{expected_hash}' qrc:", csp)
            script_src = csp.split(";", 2)[1]
            self.assertNotIn("unsafe-inline", script_src)
            self.assertNotIn("unsafe-eval", script_src)

    def test_build_react_shell_fails_clearly_when_vite_output_missing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = pathlib.Path(td)
            with self.assertRaisesRegex(FileNotFoundError, "npm run build:ui"):
                build_react_shell(
                    out_path=tmp / "out.html",
                    js_path=tmp / "missing.js",
                    css_path=tmp / "missing.css",
                )


if __name__ == "__main__":
    unittest.main()
