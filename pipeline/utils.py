"""Shared utilities for pipeline nodes."""
import re
from difflib import SequenceMatcher


def normalize_string(s: str) -> str:
    """Normalize a string for fuzzy matching: lowercase, remove punctuation, strip spaces."""
    s = s.lower()
    s = re.sub(r'[^\w\s]', '', s)  # remove punctuation
    s = re.sub(r'\s+', '', s)  # remove all whitespace
    return s


def fuzzy_match_node(node_name: str, node_names: list[str], threshold: float = 0.6) -> str | None:
    """Try to match a node name against a list of node names using fuzzy matching.

    Returns the matched node name from node_names, or None if no match found.
    Uses normalized string comparison and containment check.
    """
    normalized_input = normalize_string(node_name)

    # First try exact match after normalization
    for name in node_names:
        if normalize_string(name) == normalized_input:
            return name

    # Then try containment (one contains the other)
    for name in node_names:
        norm_name = normalize_string(name)
        if norm_name in normalized_input or normalized_input in norm_name:
            return name

    # Finally try SequenceMatcher for similarity
    best_match = None
    best_ratio = 0.0
    for name in node_names:
        ratio = SequenceMatcher(None, normalized_input, normalize_string(name)).ratio()
        if ratio > best_ratio and ratio >= threshold:
            best_ratio = ratio
            best_match = name

    return best_match