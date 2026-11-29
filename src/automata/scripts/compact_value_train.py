"""Train the compact value model on self-play shards (GPU when available).

Holds out whole games for validation and compares the model with two
references on them: a coin flip, and the material count the heuristic leaf
uses today (life counters, gold, minions), squashed the same way.

  PYTHONPATH=src python -m automata.scripts.compact_value_train \\
      --data runs/compact-value/data --out runs/compact-value/model-v1.npz
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

from automata.search.compact_value import _GLOBAL_FEATURES, _TEAM_FEATURES


def _load(data: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    xs, ys, gs = [], [], []
    for path in sorted(data.glob("*.npz")):
        shard = np.load(path)
        xs.append(shard["x"])
        ys.append(shard["y"])
        gs.append(shard["game"])
    return np.concatenate(xs), np.concatenate(ys), np.concatenate(gs)


def _material_probability(x: np.ndarray) -> np.ndarray:
    """The heuristic leaf's material count from the features: life counters,
    0.1 per coin, 0.25 per minion value point (battle zone by type, others
    as melee), squashed by tanh(material / 5)."""
    ours = _GLOBAL_FEATURES
    theirs = _GLOBAL_FEATURES + _TEAM_FEATURES

    def material(t: int) -> np.ndarray:
        life = x[:, t + 0] * 10.0
        gold = x[:, t + 1] * 20.0
        minions = (
            2 * x[:, t + 7] * 6.0
            + 2 * x[:, t + 8] * 4.0
            + 4 * x[:, t + 9] * 2.0
            + 2 * x[:, t + 10] * 8.0
        )
        return life + 0.1 * gold + 0.25 * minions

    value = np.tanh((material(ours) - material(theirs)) / 5.0)
    return np.clip((value + 1.0) / 2.0, 1e-4, 1 - 1e-4)


def _log_loss(p: np.ndarray, y: np.ndarray) -> float:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--hidden", type=int, default=256)
    parser.add_argument("--validation-share", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    x, y, game = _load(args.data)
    games = np.unique(game)
    rng = np.random.default_rng(args.seed)
    held_out = set(rng.choice(games, int(len(games) * args.validation_share), replace=False))
    val = np.array([g in held_out for g in game])
    x_train, y_train, x_val, y_val = x[~val], y[~val], x[val], y[val]
    mean = x_train.mean(axis=0)
    scale = x_train.std(axis=0) + 1e-3

    device = "cuda" if torch.cuda.is_available() else "cpu"
    torch.manual_seed(args.seed)
    model = nn.Sequential(
        nn.Linear(x.shape[1], args.hidden),
        nn.ReLU(),
        nn.Dropout(0.1),
        nn.Linear(args.hidden, args.hidden // 2),
        nn.ReLU(),
        nn.Linear(args.hidden // 2, 1),
    ).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    loss_fn = nn.BCEWithLogitsLoss()

    def tensor(a: np.ndarray) -> torch.Tensor:
        return torch.as_tensor(a, dtype=torch.float32, device=device)

    xt, yt = tensor((x_train - mean) / scale), tensor(y_train)
    xv = tensor((x_val - mean) / scale)
    best: tuple[float, list[np.ndarray] | None] = (float("inf"), None)
    for epoch in range(args.epochs):
        model.train()
        order = torch.randperm(len(xt), device=device)
        for start in range(0, len(order), 4096):
            batch = order[start : start + 4096]
            optimizer.zero_grad()
            loss = loss_fn(model(xt[batch]).squeeze(1), yt[batch])
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            p_val = torch.sigmoid(model(xv).squeeze(1)).cpu().numpy()
        val_loss = _log_loss(p_val, y_val)
        if val_loss < best[0]:
            best = (
                val_loss,
                [t.detach().cpu().numpy().copy() for t in model.state_dict().values()],
            )
        print(f"epoch {epoch + 1:2d}  validation log-loss {val_loss:.4f}", flush=True)

    weights = best[1]
    assert weights is not None
    layers = [(weights[i].T, weights[i + 1]) for i in range(0, len(weights), 2)]
    payload = {"mean": mean, "scale": scale, "depth": np.array(len(layers))}
    for index, (w, b) in enumerate(layers):
        payload[f"w{index}"], payload[f"b{index}"] = w, b
    digest = hashlib.sha256(b"".join(np.ascontiguousarray(v).tobytes() for v in payload.values()))
    payload["digest"] = np.array(digest.hexdigest())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez(args.out, **payload)

    from automata.search.compact_value import CompactValueModel

    exported = CompactValueModel(args.out)
    p_model = np.array([exported.win_probability(row) for row in x_val])
    p_material = _material_probability(x_val)
    report = {
        "rows": len(x),
        "games": len(games),
        "validation_games": len(held_out),
        "model_log_loss": _log_loss(p_model, y_val),
        "material_log_loss": _log_loss(p_material, y_val),
        "coin_flip_log_loss": _log_loss(np.full_like(y_val, 0.5), y_val),
        "model_accuracy": float(np.mean((p_model > 0.5) == (y_val > 0.5))),
        "material_accuracy": float(np.mean((p_material > 0.5) == (y_val > 0.5))),
        "digest": exported.digest,
    }
    args.out.with_suffix(".json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
