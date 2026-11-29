"""Canonical tokenizer for BM25-style retrieval.

Chinese characters are emitted as single-character tokens (no word
segmentation dependency); non-CJK runs are lowered and stripped of
punctuation. Both the chunk index and the community pre-filter must use
this function so their scores remain comparable.
"""

from __future__ import annotations

import re


def tokenize(text: str) -> list[str]:
    tokens = []
    for segment in re.split(r"\s+", text):
        i = 0
        while i < len(segment):
            char = segment[i]
            if "一" <= char <= "鿿":
                tokens.append(char)
                i += 1
            else:
                word = ""
                while i < len(segment) and not ("一" <= segment[i] <= "鿿"):
                    word += segment[i]
                    i += 1
                word = re.sub(r"[^\w]", "", word).lower()
                if word:
                    tokens.append(word)
    return tokens
