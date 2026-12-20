"""Pure-Python security policy helpers for Matn's QWebEnginePage host.

Kept free of PySide6 imports so navigation, popup, permission, and settings
policies can be unit-tested on headless environments without Qt installed.
"""
from __future__ import annotations

import pathlib
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

# QWebEngineSettings attribute names explicitly forced off for the privileged shell.
DISABLED_WEB_SETTINGS: tuple[str, ...] = (
    "LocalContentCanAccessRemoteUrls",
    "AllowRunningInsecureContent",
    "JavascriptCanOpenWindows",
    "PluginsEnabled",
    "AllowGeolocationOnInsecureOrigins",
    "ScreenCaptureEnabled",
    "FullScreenSupportEnabled",
)


def is_allowed_navigation_url(
    url_str: str,
    trusted_html: pathlib.Path,
    *,
    allow_blank: bool = True,
) -> bool:
    """Allow navigation ONLY to the exact resolved local trusted HTML bundle.

    Blocks external HTTP(S)/FTP origins, remote SMB file URLs, javascript:/data:
    schemes, sibling local files, query-string confusion, and path traversal.
    """
    raw = str(url_str or "").strip()
    if not raw:
        return False
    if allow_blank and raw == "about:blank":
        return True

    parsed = urlsplit(raw)
    if parsed.scheme.lower() != "file":
        return False
    if parsed.netloc not in ("", "localhost"):
        return False
    if parsed.query:
        return False

    decoded_path = unquote(parsed.path or "")
    if ".." in decoded_path.split("/"):
        return False

    try:
        candidate = pathlib.Path(url2pathname(parsed.path)).resolve()
        expected = pathlib.Path(trusted_html).resolve()
    except (OSError, ValueError):
        return False

    return candidate == expected


def should_allow_popup() -> bool:
    """Block all popup / new-window requests from the privileged desktop shell."""
    return False


def should_grant_permission() -> bool:
    """Deny all browser feature permissions (camera, mic, geolocation, clipboard, etc.)."""
    return False


def connect_permission_denial(page, *, denied_policy=None) -> str:
    """Connect permission denial to Qt's actual signal (not a virtual override).

    Supports Qt 6.8+ ``permissionRequested`` (QWebEnginePermission.deny) first,
    with fallback to Qt 6.6–6.7 ``featurePermissionRequested`` + ``setFeaturePermission``.
    Returns the attached signal name: 'permissionRequested', 'featurePermissionRequested', or 'none'.
    """
    perm_sig = getattr(page, "permissionRequested", None)
    if perm_sig is not None and callable(getattr(perm_sig, "connect", None)):
        def _on_permission_requested(permission) -> None:
            if should_grant_permission():
                if hasattr(permission, "grant"):
                    permission.grant()
            elif hasattr(permission, "deny"):
                permission.deny()

        perm_sig.connect(_on_permission_requested)
        return "permissionRequested"

    feat_sig = getattr(page, "featurePermissionRequested", None)
    if feat_sig is not None and callable(getattr(feat_sig, "connect", None)):
        def _on_feature_permission_requested(security_origin, feature) -> None:
            if not should_grant_permission() and denied_policy is not None:
                page.setFeaturePermission(security_origin, feature, denied_policy)

        feat_sig.connect(_on_feature_permission_requested)
        return "featurePermissionRequested"

    return "none"


def apply_web_settings(settings_obj, web_attr_enum) -> list[str]:
    """Disable high-risk QWebEngineSettings flags when supported by the Qt version."""
    applied: list[str] = []
    for name in DISABLED_WEB_SETTINGS:
        attr = getattr(web_attr_enum, name, None)
        if attr is not None:
            settings_obj.setAttribute(attr, False)
            applied.append(name)
    return applied
