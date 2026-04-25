#!/usr/bin/env python3
"""v2 Appendix T.1: Token measurement for CLAUDE.md compliance."""
import sys
import os
try:
    import tiktoken
    enc = tiktoken.get_encoding("cl100k_base")
    def count(text): return len(enc.encode(text))
except ImportError:
    # Fallback: rough estimate (1 token ≈ 4 chars)
    def count(text): return len(text) // 4

def main():
    if len(sys.argv) < 2:
        print("Usage: measure-tokens.py <file> [<file>...]", file=sys.stderr)
        sys.exit(1)
    total = 0
    for path in sys.argv[1:]:
        if not os.path.isfile(path):
            print(f"SKIP (not a file): {path}", file=sys.stderr)
            continue
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        lines = text.count("\n") + 1
        tokens = count(text)
        total += tokens
        print(f"{path}: lines={lines} tokens={tokens}")
    print(f"TOTAL: tokens={total}")
    # v2 §5.1 target: Tier 1 + Tier 2 ≤ 900 tokens
    if total > 900:
        print(f"WARN: exceeds v2 §5.1 budget (≤900)", file=sys.stderr)
        sys.exit(2)

if __name__ == "__main__":
    main()
