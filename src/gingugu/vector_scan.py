"""Score one query vector against many stored ones in a single pass.

The semantic pool used to call ``embeddings.cosine`` once per stored vector, in
pure Python: about 6,100 calls per search on a 6,354-memory brain, 81% of
``search()`` time, growing linearly with the brain. One matrix product does the
same arithmetic in float64 - the precision of the Python loop - so every score,
and therefore every ranking, is unchanged (tests/test_vector_scan.py). Measured
on bench v2 (2026-12-17): 539 -> 74 ms per search.

numpy is a declared dependency for this (it always came in through fastembed).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np


def cosine_many(
    query: Sequence[float],
    blobs: Sequence[bytes],
    overrides: Mapping[int, Sequence[float]] | None = None,
) -> list[float]:
    """Cosine of ``query`` with each float32 blob, as built-in floats.

    ``overrides`` maps a row index to a vector that replaces that row's blob -
    a long memory is scored on its chosen piece, not its head vector. A zero
    vector on either side scores 0.0, as ``embeddings.cosine`` does.

    Built-in floats, not numpy scalars: a ``numpy.float32`` once reached the MCP
    serializer, which stringified it.
    """
    if not blobs:
        return []
    q = np.asarray(query, dtype=np.float64)
    mat = np.frombuffer(b"".join(blobs), dtype="<f4").reshape(len(blobs), -1)
    mat = mat.astype(np.float64)
    for i, vec in (overrides or {}).items():
        mat[i] = np.asarray(vec, dtype=np.float64)
    norms = np.linalg.norm(mat, axis=1) * np.linalg.norm(q)
    dots = mat @ q
    with np.errstate(divide="ignore", invalid="ignore"):
        sims = np.where(norms > 0.0, dots / norms, 0.0)
    return [float(s) for s in sims]
