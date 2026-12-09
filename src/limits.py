"""Input limits shared by the API (serve.py) and the data contract tests."""
MAX_TEXTS = 64      # one request = at most one page of moderator work
MAX_CHARS = 2000    # PTC sentences: p95 ≈ 47 words, longest ≈ 130 words
