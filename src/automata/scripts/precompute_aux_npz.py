"""Write each game's auxiliary targets beside its chunks (``aux-targets.npz``), so the trainer's
loader processes (``train_gen1_npz --loader-procs``) read one small array per value chunk.

Example:
    PYTHONPATH=src .venv/bin/python -m automata.scripts.precompute_aux_npz \\
        --data runs/arms/arm-a /home/jonathan/Dados/goa2-arms/round-d --procs 8
"""

from __future__ import annotations

import argparse
import multiprocessing
import os
from pathlib import Path

import numpy as np

from automata.scripts.train_gen1_npz import AUX_FILE, AUX_NAMES, AUX_SCALE, _aux_targets


def _write(game_dir: Path) -> bool:
    path = game_dir / AUX_FILE
    if path.exists():
        return False
    chunks = _aux_targets.__wrapped__(game_dir)  # uncached: one game per call
    tmp = game_dir / f".{AUX_FILE}.tmp.npz"
    np.savez(
        tmp,
        names=np.asarray(AUX_NAMES),
        scale=AUX_SCALE,
        **{f"chunk_{i}": chunk for i, chunk in enumerate(chunks)},
    )
    os.replace(tmp, path)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, nargs="+", required=True)
    parser.add_argument("--procs", type=int, default=8)
    args = parser.parse_args()
    games = sorted(
        meta.parent
        for root in args.data
        for split in ("train", "validation")
        for meta in (root / split).rglob("meta.json")
        if not any(p.startswith(".") for p in meta.parent.relative_to(root / split).parts)
    )
    with multiprocessing.get_context("fork").Pool(args.procs) as pool:
        written = sum(pool.imap_unordered(_write, games, chunksize=64))
    print(f"{len(games)} games, {written} written, {len(games) - written} already there")


if __name__ == "__main__":
    main()
