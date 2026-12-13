"""Basit KeyValues (VDF/ACF) metin ayrıştırıcısı."""
from __future__ import annotations

import re

_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])')


def parse_vdf(text: str) -> dict:
    root: dict = {}
    stack: list[dict] = [root]
    pending_key: str | None = None
    for m in _TOKEN.finditer(text or ""):
        s, brace = m.group(1), m.group(2)
        if brace == "{":
            new: dict = {}
            if pending_key is not None:
                stack[-1][pending_key] = new
                pending_key = None
            stack.append(new)
        elif brace == "}":
            if len(stack) > 1:
                stack.pop()
            pending_key = None
        else:
            s = s.replace("\\\\", "\\").replace('\\"', '"')
            if pending_key is None:
                pending_key = s
            else:
                stack[-1][pending_key] = s
                pending_key = None
    return root


def find_key(d: dict, name: str):
    """Büyük/küçük harf duyarsız anahtar araması (ilk seviye)."""
    lname = name.lower()
    for k, v in d.items():
        if k.lower() == lname:
            return v
    return None
