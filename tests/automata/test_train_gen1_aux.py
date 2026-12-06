"""Auxiliary targets: next-round changes for the viewer's side, read from value rows."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from automata.scripts.train_gen1_npz import AUX_SCALE, _aux_targets, _schema_index


def _rows(round_, viewer, own_life, enemy_life, own_gold, ally_minions, lane):
    team = np.zeros((2, 9), np.float32)
    team[0, 0], team[1, 0], team[0, 6] = own_life, enemy_life, own_gold
    units = np.zeros((4, 3), np.int64)
    unit_num = np.zeros((4, 6), np.float32)
    units[:, 0] = 5  # MINION
    units[:, 1] = [4, 4, 4, 5]  # ALLY x3, ENEMY x1
    unit_num[:ally_minions, 3] = 1.0  # positioned allies
    unit_num[3, 3] = 1.0
    # Layout from the schema, as the trainer reads it (v3 dropped a hero column).
    relation = _schema_index("HERO", "relation")
    hero = np.zeros((2, relation + 1), np.int64)
    hero[:, relation] = _schema_index("HERO", "relation", "ENEMY")
    hero[viewer, relation] = _schema_index("HERO", "relation", "SELF")
    return {
        "t/TEAM/numeric": team,
        "t/TEAM/categorical": np.asarray([[3], [4]]),  # OWN, ENEMY
        "t/LANE/numeric": np.asarray([[5, 2, lane, 5]], np.float32),
        "t/GLOBAL/numeric": np.asarray([[round_, 1, 2, 2, 1, 572]], np.float32),
        "t/UNIT/categorical": units,
        "t/UNIT/numeric": unit_num,
        "t/HERO/categorical": hero,
        "red": np.asarray(viewer == 0),
    }


def _chunk(path: Path, rows: list[dict]) -> None:
    np.savez(path, **{key: np.stack([row[key] for row in rows]) for key in rows[0]})


def test_next_round_changes_per_viewer_across_chunks(tmp_path: Path) -> None:
    r1v0 = _rows(1, 0, own_life=8, enemy_life=8, own_gold=3, ally_minions=3, lane=0.0)
    r1v1 = _rows(1, 1, own_life=8, enemy_life=8, own_gold=5, ally_minions=3, lane=0.0)
    r2v0 = _rows(2, 0, own_life=7, enemy_life=8, own_gold=7, ally_minions=1, lane=-1.0)
    r2v1 = _rows(2, 1, own_life=8, enemy_life=7, own_gold=5, ally_minions=3, lane=1.0)
    _chunk(tmp_path / "value-00000.npz", [r1v0, r1v1, r2v0])
    _chunk(tmp_path / "value-00001.npz", [r2v1])
    (tmp_path / "meta.json").write_text(json.dumps({"value_chunks": 2}))

    first, second = _aux_targets(tmp_path)

    assert first.shape == (3, len(AUX_SCALE)) and second.shape == (1, len(AUX_SCALE))
    raw = first * AUX_SCALE
    # viewer 0: lost a life, +4 gold, two fewer allied minions, lane one zone back
    np.testing.assert_allclose(raw[0], [-1, 0, 4, 0, -2, 0, -1])
    # viewer 1 is paired with its own next-round row in the next chunk
    np.testing.assert_allclose(raw[1], [0, -1, 0, 0, 0, 0, 1])
    # the last round has no next round to compare with
    assert np.isnan(first[2]).all() and np.isnan(second[0]).all()


def test_chunks_loaded_ahead_are_the_same_chunks_in_the_same_order(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Loading the next steps while one trains (06/12) must not change what
    each step trains on: the draw is the one the loop always made."""
    import random
    from concurrent.futures import ThreadPoolExecutor

    import automata.scripts.train_gen1_npz as trainer

    chunks = [("policy", f"p{i}") for i in range(7)] + [("value", f"v{i}") for i in range(5)]
    pools = {
        "policy": ([c for c in chunks if c[0] == "policy"], 3),
        "value": ([c for c in chunks if c[0] == "value"], 2),
    }

    def inline(steps: int) -> list[list[tuple[str, str]]]:  # the loop's draw before 06/12
        rng, queues, out = random.Random(7), {"policy": [], "value": []}, []
        for _ in range(steps):
            batch = []
            for name, (pool, k) in pools.items():
                if k and len(queues[name]) < k:
                    more = list(pool)
                    rng.shuffle(more)
                    queues[name].extend(more)
                batch += queues[name][:k]
                queues[name] = queues[name][k:]
            out.append(batch)
        return out

    monkeypatch.setattr(trainer, "_load", lambda chunk, winners: chunk)
    batches = trainer._step_batches(pools, {"policy": [], "value": []}, random.Random(7), 9)
    with ThreadPoolExecutor(4) as pool:
        ahead = list(trainer._loaded_ahead(batches, {}, pool))
    assert [chunks for chunks, _ in ahead] == inline(9)
    assert all(loaded == chunks for chunks, loaded in ahead)
