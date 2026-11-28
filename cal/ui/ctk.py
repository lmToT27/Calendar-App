"""Import CustomTkinter without rewriting its installed Linux fonts.

Nix store files are read-only.  ``shutil.copy`` preserves that mode when
CustomTkinter first installs its fonts into ``~/.fonts``; later imports then
fail because CustomTkinter tries to overwrite the same files.  Skip only those
copies when their destination already exists.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

_CTK_FONT_FILES = {
    "Roboto-Regular.ttf",
    "Roboto-Medium.ttf",
    "CustomTkinter_shapes_font.otf",
}
_shutil_copy = shutil.copy


def _copy_font_if_missing(src, dst, *, follow_symlinks=True):
    destination = Path(dst)
    if destination.is_dir():
        destination /= os.path.basename(src)
    if destination.name in _CTK_FONT_FILES and destination.exists():
        return str(destination)
    return _shutil_copy(src, dst, follow_symlinks=follow_symlinks)


shutil.copy = _copy_font_if_missing
try:
    import customtkinter as ctk
finally:
    shutil.copy = _shutil_copy

__all__ = ["ctk"]
