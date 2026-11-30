"""How often a bot picks what a human picked, over the human's recorded games.

For every real choice the human made (two or more options, not automatic,
not undone), the game is rebuilt from its replay up to that point and the
bot is asked what it would do. Prints agreement by kind of decision and
writes every disagreement, for review, to ``--out``.

  PYTHONPATH=src python -m automata.scripts.human_match_rate \\
      --games 76c6daf1fb4c:hero_xargatha 44103491e8d8:hero_silverarrow --out match.json
"""

from __future__ import annotations

import argparse
import json
import logging
from collections import Counter
from pathlib import Path
from typing import Any


def _norm(value: Any) -> str:
    if hasattr(value, "model_dump"):
        value = value.model_dump()
    if isinstance(value, dict) and "card_id" in value:
        value = value["card_id"]
    if isinstance(value, dict) and {"q", "r", "s"} <= value.keys():
        value = {key: value[key] for key in ("q", "r", "s")}
    return json.dumps(value, sort_keys=True, default=str)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--games", nargs="+", required=True, help="<game id>:<hero id>")
    parser.add_argument("--replays", type=Path, default=Path("data/replays"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    logging.disable(logging.INFO)

    from automata.agents.heuristic_agent import HeuristicAgent
    from goa2.bootstrap import register_all_effects
    from goa2.domain.hex import Hex
    from goa2.domain.input import selection_value
    from goa2.domain.types import HeroID
    from goa2.server.replay import effective_indices, load_replay, rebuild_session_for_rewind

    register_all_effects()
    agent = HeuristicAgent(seed=0, live_hints=True)
    rows: list[dict[str, Any]] = []
    for spec in args.games:
        game_id, hero_id = spec.split(":")
        path = str(args.replays / f"{game_id}.jsonl")
        _, decisions = load_replay(path)
        in_force = set(effective_indices(decisions))
        for index, decision in enumerate(decisions):
            if (
                index not in in_force
                or decision.get("hero") != hero_id
                or decision.get("type") not in ("commit", "input")
                or decision.get("automatic")
            ):
                continue
            try:
                session = rebuild_session_for_rewind(path, index)
                state = session.state
                if decision["type"] == "commit":
                    hero = state.get_hero(HeroID(hero_id))
                    assert hero is not None
                    if len(hero.hand) < 2:
                        continue
                    planned = agent.choose_planning(state, hero)
                    kind = "CARD"
                    bot = planned.card.id if planned.card is not None else str(planned.kind)
                    human = decision.get("card")
                    legal = {_norm(card.id) for card in hero.hand}
                    zone = None
                else:
                    request = session.advance().input_request
                    if request is None or len(request.options or []) + request.can_skip < 2:
                        continue
                    kind = request.request_type.value
                    bot = agent.choose_input(state, request)
                    human = decision.get("sel")
                    legal = {_norm(selection_value(option)) for option in request.options}
                    legal |= {_norm(option.id) for option in request.options}
                    if request.can_skip:
                        legal.add(_norm("SKIP"))
                    zone = None
                    if isinstance(human, dict) and isinstance(bot, dict) and "q" in human:
                        zone = state.board.get_zone_for_hex(
                            Hex(q=human["q"], r=human["r"], s=human["s"])
                        ) == state.board.get_zone_for_hex(Hex(q=bot["q"], r=bot["r"], s=bot["s"]))
            except Exception as exc:  # an old replay may not rebuild on today's engine
                rows.append(
                    {"game": game_id, "index": index, "error": f"{type(exc).__name__}: {exc}"}
                )
                break
            if _norm(human) not in legal:
                # The rebuilt request is not the one the human answered (an
                # older engine took another path here): not comparable.
                rows.append({"game": game_id, "index": index, "misaligned": kind})
                continue
            rows.append(
                {
                    "game": game_id,
                    "hero": hero_id,
                    "index": index,
                    "round": decision.get("r"),
                    "turn": decision.get("t"),
                    "kind": kind,
                    "human": human,
                    "bot": bot,
                    "agree": _norm(human) == _norm(bot),
                    "same_zone": zone,
                }
            )
        done = [row for row in rows if row.get("game") == game_id and "agree" in row]
        errors = [row for row in rows if row.get("game") == game_id and "error" in row]
        skipped = sum(1 for row in rows if row.get("game") == game_id and "misaligned" in row)
        print(
            f"{game_id} {hero_id}: {sum(r['agree'] for r in done)}/{len(done)} agree"
            + (f", {skipped} misaligned skipped" if skipped else "")
            + (
                f"; stopped at decision {errors[0]['index']}: {errors[0]['error']}"
                if errors
                else ""
            ),
            flush=True,
        )

    scored = [row for row in rows if "agree" in row]
    totals: Counter[str] = Counter(row["kind"] for row in scored)
    hits: Counter[str] = Counter(row["kind"] for row in scored if row["agree"])
    print(f"total: {sum(hits.values())}/{len(scored)} agree")
    for kind, count in totals.most_common():
        print(f"  {kind:22s} {hits[kind]:3d}/{count:<3d} ({100 * hits[kind] / count:.0f}%)")
    zones = [row for row in scored if row.get("same_zone") is not None]
    if zones:
        same = sum(row["same_zone"] for row in zones)
        print(
            f"  hex choices in the same zone: {same}/{len(zones)} ({100 * same / len(zones):.0f}%)"
        )
    args.out.write_text(json.dumps(rows, indent=1, default=str))


if __name__ == "__main__":
    main()
