# -*- coding: utf-8 -*-
"""Canonical deck and PPTX anonymization hooks.

Deck mappings use ``original_text -> same-length_dummy_text``. Only human-text
content leaves are traversed; dictionary keys, structural numbers, and semantic
identifiers remain unchanged.
"""
from __future__ import annotations

import copy
import hashlib
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable


ROOT = Path(__file__).resolve().parents[1]
VENDOR_PJ = ROOT / "proposal_system" / "vendor" / "pj_pt"

# Pattern policy: conservative organization names, explicit monetary amounts,
# and numeric performance units. Patterns are applied only to human-text leaves.
ORGANIZATION_NAME_PATTERN = re.compile(
    r"(?<![\w가-힣])(?:\((?:주|재|사)\)|㈜)\s*[가-힣A-Za-z0-9][가-힣A-Za-z0-9&·._-]{1,39}"
    r"|(?<![\w가-힣])[가-힣A-Za-z0-9][가-힣A-Za-z0-9&·._-]{1,39}\s*"
    r"(?:주식회사|유한회사|재단법인|사단법인|진흥원|공사|공단|협회|대학교|연구원)"
    r"(?![\w가-힣])"
)
CURRENCY_AMOUNT_PATTERN = re.compile(
    r"(?<![\w])(?:[₩$€¥]\s*)?\d+(?:,\d{3})*(?:\.\d+)?\s*"
    r"(?:원|만원|억원|조원|KRW|USD|EUR|달러|억)(?![\w가-힣])",
    re.IGNORECASE,
)
PERFORMANCE_METRIC_PATTERN = re.compile(
    r"(?<![\w])\d+(?:[,.]\d+)?\s*(?:%|퍼센트|건|명|개사|회|점|배|MOU)"
    r"(?![\w가-힣])",
    re.IGNORECASE,
)
SENSITIVE_NAME_KEY_PATTERN = re.compile(
    r"(?:^|_)(?:client|customer|company|organization|vendor|agency|institution)"
    r"(?:_safe)?_?names?(?:$|_)"
    r"|(?:자사명|회사명|고객명|발주처|수요기관|공고기관|기관명|기업명|업체명|법인명)",
    re.IGNORECASE,
)

SENSITIVE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("organization", ORGANIZATION_NAME_PATTERN),
    ("currency", CURRENCY_AMOUNT_PATTERN),
    ("metric", PERFORMANCE_METRIC_PATTERN),
)

# These values are dispatch/schema/control identifiers, paths, or enums rather
# than prose. Their keys and string values are intentionally left untouched.
PROTECTED_KEYS = frozenset(
    {
        "slide_id",
        "template_id",
        "role",
        "pack",
        "source_files",
        "confidence",
        "renderer",
        "x_band",
        "y_band",
        "type",
        "kind",
    }
)
PROTECTED_KEY_SUFFIXES = ("_id", "_key", "_path", "_file", "_url")
SLIDE_TEXT_FIELDS = frozenset(
    {
        "title",
        "key_message",
        "body",
        "fields",
        "evidence",
        "review_needed",
        "open_questions",
        "style",
    }
)

_DUMMY_HANGUL = "가나다라마바사아자차카타파하"
_DUMMY_LOWER = "abcdefghijklmnopqrstuvwxyz"
_DUMMY_UPPER = _DUMMY_LOWER.upper()
_DUMMY_DIGITS = "0123456789"


def _is_protected_key(key: Any) -> bool:
    text = str(key)
    lowered = text.lower()
    return lowered in PROTECTED_KEYS or lowered.endswith(PROTECTED_KEY_SUFFIXES)


def _transform_value(value: Any, key: Any, transform: Callable[[str, Any], str]) -> Any:
    if _is_protected_key(key):
        return value
    if isinstance(value, str):
        return transform(value, key)
    if isinstance(value, list):
        return [_transform_value(item, key, transform) for item in value]
    if isinstance(value, tuple):
        return tuple(_transform_value(item, key, transform) for item in value)
    if isinstance(value, dict):
        return {
            item_key: _transform_value(item_value, item_key, transform)
            for item_key, item_value in value.items()
        }
    return value


def _transform_deck(deck: dict, transform: Callable[[str, Any], str]) -> dict:
    result = copy.deepcopy(deck)
    meta = result.get("meta")
    if isinstance(meta, dict):
        for key in list(meta):
            if not _is_protected_key(key):
                meta[key] = _transform_value(meta[key], key, transform)
    slides = result.get("slides")
    if isinstance(slides, list):
        for slide in slides:
            if not isinstance(slide, dict):
                continue
            for key in SLIDE_TEXT_FIELDS:
                if key in slide:
                    slide[key] = _transform_value(slide[key], key, transform)
    return result


def _content_leaves(deck: dict) -> list[tuple[str, Any]]:
    leaves: list[tuple[str, Any]] = []

    def collect(text: str, key: Any) -> str:
        leaves.append((text, key))
        return text

    _transform_deck(deck, collect)
    return leaves


def _looks_like_name_value(text: str) -> bool:
    stripped = text.strip()
    return bool(stripped) and len(stripped) <= 80 and "\n" not in stripped and stripped.count(" ") <= 7


def _normalise_mapping(mapping: dict[str, str] | None) -> dict[str, str]:
    if mapping is None:
        return {}
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict of original_text -> dummy_text")
    normalised: dict[str, str] = {}
    for original in sorted(mapping):
        dummy = mapping[original]
        if not isinstance(original, str) or not isinstance(dummy, str):
            raise TypeError("mapping keys and values must be strings")
        if not original or not dummy:
            raise ValueError("mapping keys and values must be non-empty")
        if len(original) != len(dummy):
            raise ValueError("mapping must preserve character length")
        if original == dummy:
            raise ValueError("mapping dummy must differ from its original")
        normalised[original] = dummy
    if len(set(normalised.values())) != len(normalised):
        raise ValueError("mapping dummy values must be unique")
    return normalised


def _collect_sensitive_values(
    leaves: list[tuple[str, Any]],
    supplied: dict[str, str],
) -> dict[str, str]:
    categories: dict[str, str] = {original: "supplied" for original in supplied}
    for text, key in leaves:
        if SENSITIVE_NAME_KEY_PATTERN.search(str(key)) and _looks_like_name_value(text):
            categories.setdefault(text, "organization")
            continue
        for category, pattern in SENSITIVE_PATTERNS:
            for match in pattern.finditer(text):
                categories.setdefault(match.group(0), category)
    return categories


def _digest_byte(seed: bytes, position: int) -> int:
    block = position // len(seed)
    if block == 0:
        return seed[position]
    extra = hashlib.sha256(seed + block.to_bytes(4, "big")).digest()
    return extra[position % len(extra)]


def _dummy_candidate(original: str, category: str, salt: int, *, aggressive: bool = False) -> str:
    seed = hashlib.sha256(f"{category}\0{salt}\0{original}".encode("utf-8")).digest()
    chars: list[str] = []
    for index, char in enumerate(original):
        byte = _digest_byte(seed, index)
        if char.isspace():
            chars.append(char)
        elif aggressive and (char.isalnum() or "\uac00" <= char <= "\ud7a3"):
            chars.append(chr(0xE000 + ((byte + index) % 0x1900)))
        elif "\uac00" <= char <= "\ud7a3":
            if category in {"currency", "metric"}:
                chars.append(char)
            else:
                chars.append(_DUMMY_HANGUL[byte % len(_DUMMY_HANGUL)])
        elif char.isdigit():
            chars.append(_DUMMY_DIGITS[(int(char) + 1 + byte) % len(_DUMMY_DIGITS)])
        elif "a" <= char <= "z":
            chars.append(_DUMMY_LOWER[byte % len(_DUMMY_LOWER)])
        elif "A" <= char <= "Z":
            chars.append(_DUMMY_UPPER[byte % len(_DUMMY_UPPER)])
        else:
            chars.append(char)
    return "".join(chars)


def _validate_collision_safety(mapping: dict[str, str], corpus: list[str]) -> None:
    originals = list(mapping)
    dummies = list(mapping.values())
    for original, dummy in mapping.items():
        if any(dummy in text for text in corpus):
            raise ValueError("mapping dummy collides with original deck text")
        if any(other in dummy or dummy in other for other in originals):
            raise ValueError("mapping dummy overlaps an original mapping key")
    for index, dummy in enumerate(dummies):
        for other in dummies[index + 1 :]:
            if dummy in other or other in dummy:
                raise ValueError("mapping dummy values overlap")


def _candidate_is_safe(
    candidate: str,
    original: str,
    corpus: list[str],
    originals: set[str],
    used_dummies: set[str],
) -> bool:
    if len(candidate) != len(original) or candidate == original:
        return False
    if any(candidate in text for text in corpus):
        return False
    if any(key in candidate or candidate in key for key in originals):
        return False
    if any(value in candidate or candidate in value for value in used_dummies):
        return False
    return True


def _build_mapping(
    categories: dict[str, str],
    supplied: dict[str, str],
    corpus: list[str],
) -> dict[str, str]:
    result = dict(supplied)
    originals = set(categories)
    used_dummies = set(result.values())
    if result:
        _validate_collision_safety(result, corpus)

    for original in sorted(categories, key=lambda value: (-len(value), value)):
        if original in result:
            continue
        category = categories[original]
        candidate = ""
        for salt in range(512):
            candidate = _dummy_candidate(original, category, salt)
            if _candidate_is_safe(candidate, original, corpus, originals, used_dummies):
                break
        else:
            for salt in range(512, 1024):
                candidate = _dummy_candidate(original, category, salt, aggressive=True)
                if _candidate_is_safe(candidate, original, corpus, originals, used_dummies):
                    break
            else:
                raise ValueError("unable to create a collision-safe same-length dummy")
        result[original] = candidate
        used_dummies.add(candidate)

    ordered = {
        original: result[original]
        for original in sorted(result, key=lambda value: (-len(value), value))
    }
    _validate_collision_safety(ordered, corpus)
    return ordered


def _replace_text(text: str, replacements: dict[str, str]) -> str:
    result = text
    for source in sorted(replacements, key=lambda value: (-len(value), value)):
        result = result.replace(source, replacements[source])
    return result


def anonymize_deck(deck: dict, mapping: dict[str, str] | None = None) -> tuple[dict, dict]:
    """Return a deep-copied anonymized deck and deterministic original→dummy map.

    Optional mappings are reused after length and collision validation. Numeric
    Python values and protected semantic fields are never traversed.
    """
    if not isinstance(deck, dict):
        raise TypeError("deck must be a dict")
    supplied = _normalise_mapping(mapping)
    leaves = _content_leaves(deck)
    corpus = [text for text, _ in leaves]
    categories = _collect_sensitive_values(leaves, supplied)
    replacements = _build_mapping(categories, supplied, corpus)
    anonymous = _transform_deck(deck, lambda text, _key: _replace_text(text, replacements))
    return anonymous, replacements


def anonymize_text(
    text: str,
    mapping: dict[str, str] | None = None,
    *,
    extra_terms: "frozenset[str] | set[str] | None" = None,
) -> tuple[str, dict[str, str]]:
    """Anonymize a plain-text LLM bundle (prompt markdown) via the deck machinery.

    Wraps ``text`` as a single ``meta`` leaf so the same leaf-transform, pattern
    matching, and collision-safe dummy generation used for canonical decks
    applies to free-form prompt text. ``extra_terms`` (e.g. a proper-noun
    glossary) forces literal terms to be treated as sensitive even when they
    do not match the built-in organization/currency/metric patterns — prompt
    prose has no dict keys to signal intent the way canonical deck fields do.
    """
    deck = {"meta": {"text": text}}
    supplied = _normalise_mapping(mapping)
    leaves = _content_leaves(deck)
    corpus = [value for value, _ in leaves]
    categories = _collect_sensitive_values(leaves, supplied)
    for term in extra_terms or ():
        if term and term in text:
            categories.setdefault(term, "glossary")
    replacements = _build_mapping(categories, supplied, corpus)
    anonymous = _transform_deck(deck, lambda value, _key: _replace_text(value, replacements))
    return anonymous["meta"]["text"], replacements


def restore_text(text: str, mapping: dict[str, str]) -> str:
    """Invert ``anonymize_text`` given the original→dummy mapping it produced."""
    restored = restore_deck({"meta": {"text": text}}, mapping)
    return restored["meta"]["text"]


def restore_deck(deck: dict, mapping: dict[str, str]) -> dict:
    """Deep-copy a deck and invert a validated original→dummy mapping exactly."""
    if not isinstance(deck, dict):
        raise TypeError("deck must be a dict")
    forward = _normalise_mapping(mapping)
    reverse = {dummy: original for original, dummy in forward.items()}
    # Longest-first replacement avoids prefix/subsequence corruption.
    ordered_reverse = {
        dummy: reverse[dummy]
        for dummy in sorted(reverse, key=lambda value: (-len(value), value))
    }
    return _transform_deck(deck, lambda text, _key: _replace_text(text, ordered_reverse))


def _repo_path(value: str | Path, *, must_exist: bool) -> Path:
    path = Path(value).expanduser()
    resolved = path.resolve() if path.is_absolute() else (ROOT / path).resolve()
    if must_exist and not resolved.is_file():
        raise FileNotFoundError("PPTX input file not found")
    return resolved


def anonymize_pptx_path(in_pptx: str | Path, out_pptx: str | Path) -> str:
    """Run the vendor ``auto <input> <output>`` CLI with a safe argv process."""
    tool = VENDOR_PJ / "anonymize_pptx.py"
    if not tool.is_file():
        raise FileNotFoundError("vendor PPTX anonymizer not found")
    source = _repo_path(in_pptx, must_exist=True)
    target = _repo_path(out_pptx, must_exist=False)
    if source.suffix.lower() != ".pptx" or target.suffix.lower() != ".pptx":
        raise ValueError("input and output paths must use the .pptx extension")
    if source == target:
        raise ValueError("PPTX anonymization output must differ from input")
    target.parent.mkdir(parents=True, exist_ok=True)

    argv = [sys.executable, str(tool), "auto", str(source), str(target)]
    try:
        completed = subprocess.run(
            argv,
            cwd=str(VENDOR_PJ),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("vendor PPTX anonymizer timed out after 600 seconds") from exc
    except OSError as exc:
        raise RuntimeError(f"vendor PPTX anonymizer could not start ({type(exc).__name__})") from exc
    if completed.returncode != 0:
        raise RuntimeError(f"vendor PPTX anonymizer failed with exit code {completed.returncode}")
    if not target.is_file():
        raise RuntimeError("vendor PPTX anonymizer exited successfully without creating output")
    return str(target)


HOOK_POINTS = {
    "before_external_llm": "anonymize_deck",
    "after_external_return": "restore_deck",
    "pptx_level": "anonymize_pptx_path",
}
