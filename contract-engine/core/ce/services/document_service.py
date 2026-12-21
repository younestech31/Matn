"""Compatibility facade composing document rendering, export, and post-act services."""
from __future__ import annotations

from .export_service import ExportServiceMixin
from .post_acte_service import PostActeServiceMixin
from .rendering_service import RenderingServiceMixin


class DocumentServiceMixin(
    RenderingServiceMixin,
    ExportServiceMixin,
    PostActeServiceMixin,
):
    pass
