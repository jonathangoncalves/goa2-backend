"""Greedy heuristic agent.

Picks locally-best decisions from the engine's enumerated legal options using
fast static scoring.

Priorities, roughly:
- Play impactful cards (attack when a target is reachable, else advance).
- Attack enemy heroes > enemy minions (esp. in the battle zone).
- Move toward the enemy throne / the fight (push the objective).
- Defend rather than die; take the biggest number when asked.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, cast

import goa2.engine.stats as stats
from goa2.data.heroes.registry import HeroRegistry
from goa2.domain.card_knowledge import (
    CardKnowledgeStatus,
    PublicCardKnowledge,
    build_public_card_knowledge,
)
from goa2.domain.hex import Hex
from goa2.domain.input import InputRequest, selection_value
from goa2.domain.models import ActionType, CardTier, StatType, TeamColor
from goa2.domain.models.card import Card
from goa2.domain.models.unit import Hero, Minion, is_hero_unit
from goa2.domain.state import GameState
from goa2.domain.types import BoardEntityID, HeroID, UnitID
from goa2.engine.filters_hex import FastTravelDestinationFilter
from goa2.engine.phases import initiative_is_reversed
from goa2.engine.rules import (
    can_perform_action_on_card,
    find_reachable_hexes,
    get_safe_zones_for_fast_travel,
    is_immune_to_actor,
    validate_target,
)
from goa2.engine.stats import compute_card_stats
from goa2.engine.topology import get_topology_service

from .contracts import PlanningDecision

# CHOOSE_ACTION priority (higher = preferred as the played action).
_ACTION_PRIORITY = {
    ActionType.ATTACK: 5,
    ActionType.SKILL: 4,
    ActionType.MOVEMENT: 3,
    # When the engine offers fast travel it has already proved there is a safe
    # destination. Prefer that free zone reposition over ordinary movement,
    # while still yielding to an actionable attack or skill.
    ActionType.FAST_TRAVEL: 3.5,
    ActionType.DEFENSE: 2,
    ActionType.CLEAR: 1,
    ActionType.HOLD: 0,
}

# Live-bot hints (``HeuristicAgent(live_hints=True)``): what usually holds, as
# small nudges, plus expert per-hero exceptions. Only the bot people play
# against uses them; training keeps the plain heuristic so it can find its own.
# With no enemy hero within this distance there is no fight to prepare for:
_CONTACT_DISTANCE = 6
# ...so getting into position beats a skill (cards scoring a movement) ...
_LIVE_ADVANCE_BONUS = 0.5
# ...and an attack card is worth keeping for the contact to come.
_LIVE_KEEP_ATTACK_PENALTY = 0.5
# Round-1 cards these heroes want first (Jonathan, 28/11/2026): Gydion fills
# his spellbook, Snorri lays his runes, Ignatia picks the coin side,
# Silverarrow's skill is a fast travel.
_LIVE_OPENING_CARD_IDS = frozenset(
    {"prepare_spells", "inscribe_the_runes", "equilibrium", "trailblazer"}
)
_LIVE_OPENING_BONUS = 1.5
# The cards that bring a hero's pieces in, the piece, and where it can go:
# "radius" (any space in the card's radius), "adjacent" (beside the hero) or
# "adjacent_or_spawn" (beside him, or a spawn point in radius). Without the
# pieces the hero's other skills do nothing (game 4aa7a270ccab: Widget played
# 8 Pyro skills for the move alone). Not opening cards: far from the fight the
# pieces are useless (Jonathan, 05/12), so the push holds while none of them
# is in a battle zone and the card can put one there. Trinkets' gold Rapid
# Redeployment also places the Turret, but it is a gold card with a kill mode.
_PIECE_CARDS: dict[str, tuple[str, str]] = {
    "dragon_bond": ("pyro", "radius"),  # Widget
    "awaken": ("zombie", "adjacent_or_spawn"),  # Mortimer
    "mystic_saplings": ("tree", "radius"),  # Wuk
    "salvage_parts": ("turret", "adjacent"),  # Trinkets
}
_TURRET_ID = BoardEntityID("trinkets_turret")
# The engine's clear action (goa2 engine/steps/cards.py); a count follows it.
_CLEAR_PROMPT = "Select tokens to clear."
# Razzle: which of her pieces performs the action (goa2.engine.steps.pieces).
_PIECE_PROMPT = "Choose which of you performs this action."
# Ending a move where an enemy hero who still acts this turn can hit with the
# attack they revealed, holding no card that blocks it: half a zone, per such
# hero (Jonathan, 05/12; Misa stepped next to two or more enemies 39% of the time).
_EXPOSURE_PENALTY = 5.0
# Fast travel usually beats walking (Jonathan, 29/11/2026), unless walking
# reaches another zone holding enemy units or the card's movement does
# something of its own.
_LIVE_FAST_TRAVEL_BONUS = 0.5

_POSITIONAL_ACTION_BASELINE = 3.5
_POSITIONAL_GAIN_SCALE = 10.0
_POSITIONAL_ACTION_CEILING = math.nextafter(float(_ACTION_PRIORITY[ActionType.SKILL]), -math.inf)
_DODGE_RISK_MIN_PENALTY = 2.0
_DODGE_RISK_MAX_PENALTY = 4.0


@dataclass
class _DodgeScoreContext:
    """Public, per-score facts shared by every legal attack target."""

    knowledge: PublicCardKnowledge | None = None
    definitions: dict[str, Hero | None] = field(default_factory=dict)
    loadouts: dict[str, list[list[Card]] | None] = field(default_factory=dict)


def _is_reversed_initiative(state: GameState) -> bool:
    """Backward-compatible local name for the engine's canonical predicate."""
    return initiative_is_reversed(state)


class HeuristicAgent:
    def __init__(
        self,
        seed: int = 0,
        *,
        live_hints: bool = False,
        exact_cards: bool = False,
        card_rules: bool = True,
        try_options: bool = True,
        try_upgrades: bool = False,
    ) -> None:
        """``exact_cards``: ask the engine's own card menu, on a copy of the
        game, which actions each card offers here (every card text, ~15 ms a
        card), instead of the quick static checks. For real decisions and the
        search root; simulations keep the quick checks.

        ``try_upgrades``: choose each upgrade by playing the next round on a copy
        once per option (~0.4 s an option). For real decisions (live bots,
        sweeps); simulations and generation draw within the offer instead."""
        import random

        self._rng = random.Random(seed)
        self._live_hints = live_hints
        self._exact_cards = exact_cards
        # Off only to measure what reading card texts is worth (arena "cards"):
        # attack targeting rules, Reload!'s copy, skills' first choice.
        self._card_rules = card_rules
        # (request, state, team, enemies) of the latest hex request scored.
        self._enemies_memo: tuple[Any, ...] | None = None
        # "Choose one" modes and which spell to cast: tried on a copy (below).
        self._try_options = try_options
        self._trials_memo: tuple[Any, ...] | None = None
        self._try_upgrades = try_upgrades
        # (hero id, {card id: lives ahead}) of the latest upgrade tried on a
        # copy, read by the training recorder; None after a drawn one.
        self.upgrade_scores: tuple[str, dict[str, float]] | None = None
        # (request, state, {card id: rehearsed defense blocks?}).
        self._defense_memo: tuple[Any, ...] | None = None
        # (request, state, hero id, threats) for the exposure penalty.
        self._threats_memo: tuple[Any, ...] | None = None
        # (request, state, mover) of the latest hex request scored.
        self._mover_memo: tuple[Any, ...] | None = None

    # --- helpers -----------------------------------------------------------
    def _enemy_positions(self, state: GameState, team: TeamColor) -> list[Any]:
        """Where the enemies worth closing in on are. An immune unit (a heavy
        minion with friendly support, Death Seeker) is not, since bots kept
        parking next to an immune heavy (live game 02/12). Not even one kill
        from open: then it pulled as hard as its last supporter, and three bots
        stood at the heavy while nobody went for the supporter (05/12). The
        supporter, a plain minion, still pulls; once it falls the heavy does."""
        enemy = TeamColor.BLUE if team == TeamColor.RED else TeamColor.RED
        actor = next((str(h.id) for h in state.teams[team].heroes), None)
        out = []
        for unit in [*state.teams[enemy].heroes, *state.teams[enemy].minions]:
            if actor is not None and is_immune_to_actor(unit, state, actor):
                continue
            out.extend(state.get_positions(str(unit.id)))
        return out

    def _unit_team(self, state: GameState, uid: str) -> TeamColor | None:
        owner_id = state.hero_owner_id(uid)
        for color, team in state.teams.items():
            if any(str(u.id) == owner_id for u in [*team.heroes, *team.minions]):
                return color
        return None

    def _zone_of(self, state: GameState, loc: Any) -> str | None:
        for zid, zone in state.board.zones.items():
            if loc in zone.hexes:
                return zid
        return None

    # --- planning ----------------------------------------------------------
    def choose_planning(self, state: GameState, hero: Hero) -> PlanningDecision:
        if not hero.hand:
            return PlanningDecision.pass_()
        # Highest score; ties at random. Acting first or last near enemies is
        # situational (last lets you step away from someone closing in), so the
        # acting order is not a tie-break.
        # The enemies do not depend on the card: once for the whole hand.
        enemies = self._enemy_positions(state, hero.team or TeamColor.RED)
        best = max(
            hero.hand,
            key=lambda card: (self.score_card(state, hero, card, enemies), self._rng.random()),
        )
        return PlanningDecision.commit(best)

    def score_card(
        self, state: GameState, hero: Hero, card: Card, enemies: list[Any] | None = None
    ) -> float:
        """Static desirability of committing ``card`` for ``hero`` (higher = better).

        Public so the search layer can reuse it as an expansion prior. Pure and
        side-effect free; does not consult the RNG (callers break ties).
        ``enemies``: ``_enemy_positions`` for the hero's team, when scoring a
        whole hand in the same state.
        """
        scored_actions = self.card_actions(state, hero, card, enemies)
        if not scored_actions:
            return 0.0

        best_score = max(score for score, _, _ in scored_actions)
        if not any(is_primary for score, is_primary, _ in scored_actions if score == best_score):
            # Primary card text generally resolves only for primary actions.
            # Encode that preference solely as a tie-break, not as a material
            # heuristic penalty that could hide a stronger secondary action.
            best_score = math.nextafter(best_score, -math.inf)
        if self._live_hints:
            best_score += self._live_card_hint(
                state,
                hero,
                card,
                state.get_positions(str(hero.id)),
                {action for _, _, action in scored_actions},
            )
        return best_score

    def card_actions(
        self, state: GameState, hero: Hero, card: Card, enemies: list[Any] | None = None
    ) -> list[tuple[float, bool, ActionType]]:
        """``(score, is_primary, action)`` for each action this card can take
        here, as the score sees it (what ``score_card`` ranks)."""
        team = hero.team or TeamColor.RED
        positions = state.get_positions(str(hero.id))
        if enemies is None:
            enemies = self._enemy_positions(state, team)
        topology = get_topology_service()
        nearest = min(
            (topology.distance(pos, enemy, state) for pos in positions for enemy in enemies),
            default=float("inf"),
        )

        hero_id = str(hero.id)
        card_stats = compute_card_stats(state, UnitID(hero_id), card)
        actions: list[tuple[ActionType, int, bool]] = []

        primary = card.primary_action
        if primary == ActionType.DEFENSE_SKILL:
            primary = ActionType.SKILL
        if primary is not None and primary != ActionType.DEFENSE:
            actions.append((primary, card_stats.primary_value, True))

        for action, base_value in card.secondary_actions.items():
            if action == ActionType.DEFENSE:
                continue
            value = base_value
            if action in (ActionType.ATTACK, ActionType.MOVEMENT):
                stat_type = StatType.ATTACK if action == ActionType.ATTACK else StatType.MOVEMENT
                value = stats.get_computed_stat(
                    state,
                    hero.id,
                    stat_type,
                    base_value,
                    performing_card=card,
                )
            actions.append((action, value, False))

        scored_actions = []
        dodge_context = _DodgeScoreContext()
        offered = _engine_offered_actions(state, hero, card) if self._exact_cards else None
        for action, value, is_primary in actions:
            if offered is not None and action not in offered:
                continue
            attack_card, attack_range = card, card_stats.range
            # What the card's own text can do here (None: not read).
            text_open: bool | None = None
            spells: list[Card] = []
            if is_primary and self._card_rules and action in (ActionType.ATTACK, ActionType.SKILL):
                text_open = _text_open(self, state, hero, card, spells)
                if text_open is False and offered is None:
                    continue  # nothing to do: the menu would not offer it
            if action == ActionType.SKILL and is_primary and self._card_rules:
                # Reload!: the skill performs another card's primary; a spell
                # school casts a spell. An attack with a target there scores as
                # that attack (the strongest, for spells).
                copied = _copied_primary_card(state, hero, card)
                candidates = [copied] if copied is not None else spells
                for other in candidates:
                    if other.current_primary_action != ActionType.ATTACK:
                        continue
                    other_stats = compute_card_stats(state, UnitID(hero_id), other)
                    other_value = other_stats.primary_value or 0
                    if other_value > (value if action == ActionType.ATTACK else -1) and (
                        other in spells
                        or self._legal_attack_targets(
                            state, hero, other, other_stats.range, text=True
                        )
                    ):
                        action, value = ActionType.ATTACK, other_value
                        attack_card, attack_range = other, other_stats.range
            legal_attack_targets: list[tuple[str, str]] = []
            if action == ActionType.ATTACK:
                if not can_perform_action_on_card(state, hero_id, action, attack_card):
                    continue
                legal_attack_targets = self._legal_attack_targets(
                    state, hero, attack_card, attack_range, text=is_primary
                )
                # The text may reach a target the quick check cannot see (a
                # charge or a "you may move" first: Mad Dash, Combat Reflexes);
                # with no one within reach it is no real attack.
                if not legal_attack_targets and (
                    text_open is False or (offered is None and text_open is not True)
                ):
                    continue
            elif offered is None and not self._is_card_action_available(
                state, hero, card, action, card_stats.range
            ):
                continue
            score = self._card_action_score(action, value, nearest)
            if action == ActionType.ATTACK:
                score -= self._attack_dodge_risk_penalty(
                    state,
                    hero,
                    attack_card,
                    attack_range,
                    legal_targets=legal_attack_targets,
                    context=dodge_context,
                )
            scored_actions.append((score, is_primary, action))
        return scored_actions

    def _live_card_hint(
        self,
        state: GameState,
        hero: Hero,
        card: Card,
        positions: list[Any],
        actions: set[ActionType],
    ) -> float:
        """``actions``: what the card can do now."""
        hint = 0.0
        if state.round == 1 and card.id in _LIVE_OPENING_CARD_IDS:
            hint += _LIVE_OPENING_BONUS
        if card.id in _PIECE_CARDS and _pieces_wanted(state, card, positions):
            hint += _LIVE_OPENING_BONUS
        if not self._engaged(state, hero, positions):
            if ActionType.MOVEMENT in actions:
                hint += _LIVE_ADVANCE_BONUS
            if card.primary_action == ActionType.ATTACK and ActionType.ATTACK not in actions:
                hint -= _LIVE_KEEP_ATTACK_PENALTY
        return hint

    def _engaged(self, state: GameState, hero: Hero, positions: list[Any]) -> bool:
        """Close enough to the fight that a skill may beat moving: an enemy hero
        within contact distance. Never from the hero's own base while the fight
        is not beside it: Tali, respawned, spent three turns placing ice at
        home with the fight in Mid (05/12). The fight never reaches the base;
        the beach next to it may, and then the base is in the fight's reach."""
        if _idle_in_base(state, hero, positions):
            return False
        return self._enemy_hero_in_reach(state, hero, positions)

    def _enemy_hero_in_reach(self, state: GameState, hero: Hero, positions: list[Any]) -> bool:
        enemy_color = TeamColor.BLUE if hero.team == TeamColor.RED else TeamColor.RED
        topology = get_topology_service()
        return any(
            topology.distance(own, position, state) <= _CONTACT_DISTANCE
            for enemy in state.teams[enemy_color].heroes
            for position in state.get_positions(str(enemy.id))
            for own in positions
        )

    def _card_action_score(self, action: ActionType, value: int, nearest_enemy: float) -> float:
        if action == ActionType.ATTACK:
            return 15.0 + value
        if action == ActionType.SKILL:
            return 6.0
        if action == ActionType.MOVEMENT:
            # Away from the fight, moving and a skill score alike: which one is
            # worth more depends on the hero (Gydion's or Snorri's silver card
            # in round 1), so the search decides. Next to enemies a skill wins.
            return 6.0 if nearest_enemy > 2 else 5.0
        return float(_ACTION_PRIORITY.get(action, 0))

    def _is_card_action_available(
        self,
        state: GameState,
        hero: Hero,
        card: Card,
        action: ActionType,
        range_val: int,
    ) -> bool:
        """Mirror proactive action availability, with attack target feasibility."""
        hero_id = str(hero.id)
        if not can_perform_action_on_card(state, hero_id, action, card):
            return False
        if action == ActionType.ATTACK:
            return self._has_attack_target(state, hero, card, range_val)
        if action != ActionType.FAST_TRAVEL:
            return True

        team = hero.team
        if team is None:
            return False
        zone_ids = {
            zone_id
            for position in state.get_positions(hero_id)
            if (zone_id := state.board.get_zone_for_hex(position)) is not None
        }
        return any(get_safe_zones_for_fast_travel(state, team, zone_id) for zone_id in zone_ids)

    def _has_attack_target(self, state: GameState, hero: Hero, card: Card, range_val: int) -> bool:
        """Return whether the canonical target validator finds a public enemy."""
        return bool(self._legal_attack_targets(state, hero, card, range_val))

    def _legal_attack_targets(
        self, state: GameState, hero: Hero, card: Card, range_val: int, *, text: bool = False
    ) -> list[tuple[str, str]]:
        """Legal ``(attacking piece, target piece)`` pairs from public board state.

        ``text``: the card's primary attack, so also its own targeting rules
        (Snipe: exactly at maximum range, in a straight line)."""
        legal = self._range_attack_targets(state, hero, card, range_val)
        if not (text and legal and self._card_rules):
            return legal
        rules = _attack_target_rules(state, hero, card)
        if rules is None:
            return legal
        saved = state.current_actor_id
        state.current_actor_id = hero.id  # the rules measure from the actor, as in play
        try:
            return [
                pair
                for pair in legal
                if any(all(f.apply(pair[1], state, {}) for f in rule) for rule in rules)
            ]
        finally:
            state.current_actor_id = saved

    def _step_attack_targets(
        self,
        state: GameState,
        hero: Hero,
        card: Card,
        step: Any,
        reach: int,
        ctx: dict[str, Any],
    ) -> list[tuple[str, str]]:
        """Targets of one attack in a card's text, from where the hero stands or,
        after a move of up to ``reach``, roughly within range of it (then the
        attack's own extra rules, which measure from the hero, are not read)."""
        legal = self._range_attack_targets(state, hero, card, step.range_val + reach)
        if reach or not step.target_filters:
            return legal
        return [p for p in legal if all(f.apply(p[1], state, ctx) for f in step.target_filters)]

    def _castable_spells(self, state: GameState, hero: Hero, step: Any) -> list[Card]:
        """Prepared spells a spell-school card may cast that have something to
        do here (the engine does not offer a spell whose first choice is empty)."""
        owner = state.get_spellbook_owner()
        if owner is None:
            return []
        allowed = set(step.allowed_spell_ids)
        # Prepared spells lie facedown; cast, they are read face up.
        prepared = [
            spell.model_copy(update={"is_facedown": False})
            for spell in owner.spellbook
            if spell.id in allowed
        ]
        return [
            spell
            for spell in prepared
            if spell.id == "wish" or _text_open(self, state, hero, spell) is not False
        ]

    def _range_attack_targets(
        self, state: GameState, hero: Hero, card: Card, range_val: int
    ) -> list[tuple[str, str]]:
        team = hero.team or TeamColor.RED
        source_ids = state.get_piece_ids(str(hero.id)) or [str(hero.id)]
        target_ids = [
            piece_id
            for other_color, other_team in state.teams.items()
            if other_color != team
            for unit in [*other_team.heroes, *other_team.minions]
            for piece_id in (state.get_piece_ids(str(unit.id)) or [str(unit.id)])
        ]
        legal: list[tuple[str, str]] = []
        for source_id in source_ids:
            if not can_perform_action_on_card(state, source_id, ActionType.ATTACK, card):
                continue
            source = state.get_unit(UnitID(source_id))
            if source is None:
                continue
            for target_id in target_ids:
                target = state.get_unit(UnitID(target_id))
                if target is not None and validate_target(
                    source, target, ActionType.ATTACK, state, range_val
                ):
                    legal.append((source_id, target_id))
        return legal

    def _attack_dodge_risk_penalty(
        self,
        state: GameState,
        hero: Hero,
        card: Card,
        range_val: int,
        *,
        legal_targets: list[tuple[str, str]] | None = None,
        context: _DodgeScoreContext | None = None,
    ) -> float:
        """Estimate public initiative/movement risk for the safest legal target.

        The estimate deliberately reconstructs possible enemy cards from the
        static registry and public card knowledge. It never reads an enemy hand,
        facedown commitment, pending input, or private deck state.
        """
        targets = (
            legal_targets
            if legal_targets is not None
            else self._legal_attack_targets(state, hero, card, range_val)
        )
        context = context or _DodgeScoreContext()
        safest = _DODGE_RISK_MAX_PENALTY
        found_target = False
        for source_id, target_id in targets:
            found_target = True
            penalty = self._target_dodge_risk_penalty(
                state,
                hero,
                card,
                source_id,
                target_id,
                range_val,
                context=context,
            )
            if penalty == 0:
                return 0.0
            safest = min(safest, penalty)
        return safest if found_target else 0.0

    def _target_dodge_risk_penalty(
        self,
        state: GameState,
        attacker: Hero,
        attack_card: Card,
        source_id: str,
        target_id: str,
        attack_range: int,
        *,
        context: _DodgeScoreContext | None = None,
    ) -> float:
        target = state.get_unit(UnitID(target_id))
        if target is None or not is_hero_unit(target):
            return 0.0

        target_owner_id = state.hero_owner_id(target_id)
        target_hero = state.get_hero(HeroID(target_owner_id))
        if target_hero is None:
            return 0.0

        loadouts = self._public_target_loadouts(
            state,
            viewer_id=str(attacker.id),
            target=target_hero,
            context=context,
        )
        if loadouts is None:
            # Static knowledge should exist for production heroes. If a custom
            # or nonstandard definition cannot be reconstructed, retain a small
            # uncertainty adjustment rather than consulting private lifecycle.
            return _DODGE_RISK_MIN_PENALTY

        attack_initiative = stats.get_computed_stat(
            state,
            attacker.id,
            StatType.INITIATIVE,
            attack_card.get_base_stat_value(StatType.INITIATIVE),
            performing_card=attack_card,
        )
        largest_risky_set = 0
        risk_by_card_id: dict[str, bool] = {}
        for loadout in loadouts:
            risky_count = 0
            for candidate in loadout:
                candidate_id = str(candidate.id)
                if candidate_id not in risk_by_card_id:
                    risk_by_card_id[candidate_id] = self._card_can_dodge_before_attack(
                        state,
                        attacker,
                        attack_initiative,
                        candidate,
                        source_id,
                        target_id,
                        target_hero,
                        attack_range,
                    )
                risky_count += risk_by_card_id[candidate_id]
            largest_risky_set = max(largest_risky_set, risky_count)
            if largest_risky_set >= 3:
                return _DODGE_RISK_MAX_PENALTY

        if largest_risky_set == 0:
            return 0.0
        return min(
            _DODGE_RISK_MAX_PENALTY,
            _DODGE_RISK_MIN_PENALTY + largest_risky_set - 1,
        )

    def _public_target_loadouts(
        self,
        state: GameState,
        viewer_id: str,
        target: Hero,
        *,
        context: _DodgeScoreContext | None = None,
    ) -> list[list[Card]] | None:
        """Reconstruct plausible remaining loadouts without private card zones.

        Definition cards are a per-call registry snapshot, normalized once and
        then treated as read-only. This avoids another deep copy for every
        candidate and target.
        """
        context = context or _DodgeScoreContext()
        target_id = str(target.id)
        if target_id in context.loadouts:
            return context.loadouts[target_id]
        if target.name not in context.definitions:
            definition_snapshot = HeroRegistry.get(target.name)
            if definition_snapshot is not None:
                for candidate in definition_snapshot.deck:
                    candidate.is_facedown = False
            context.definitions[target.name] = definition_snapshot
        definition = context.definitions[target.name]
        if definition is None:
            context.loadouts[target_id] = None
            return None
        cards_by_id = {str(card.id): card for card in definition.deck}
        if context.knowledge is None:
            context.knowledge = build_public_card_knowledge(state, viewer_id)
        knowledge = context.knowledge.heroes.get(target_id)
        if knowledge is None:
            context.loadouts[target_id] = None
            return None

        if knowledge.status == CardKnowledgeStatus.INFERRED:
            hypotheses = knowledge.loadout_hypotheses
        elif (
            knowledge.status == CardKnowledgeStatus.EXACT
            and knowledge.active_upgraded_card_ids is not None
        ):
            from goa2.domain.card_knowledge import LoadoutHypothesis

            hypotheses = (LoadoutHypothesis(active_card_ids=knowledge.active_upgraded_card_ids),)
        else:
            # UNAVAILABLE/INCONSISTENT means public facts cannot support a
            # plausible loadout. Let the caller apply bounded minimum
            # uncertainty instead of treating every definition card as active.
            context.loadouts[target_id] = None
            return None

        unavailable = self._publicly_unavailable_card_ids(target)
        loadouts: list[list[Card]] = []
        for hypothesis in hypotheses:
            active_ids = set(knowledge.starting_card_ids)
            for upgraded_id in hypothesis.active_card_ids:
                upgraded = cards_by_id.get(str(upgraded_id))
                if upgraded is None:
                    continue
                active_ids = {
                    card_id
                    for card_id in active_ids
                    if not (
                        (starting := cards_by_id.get(card_id)) is not None
                        and starting.tier == CardTier.I
                        and starting.color == upgraded.color
                    )
                }
                active_ids.add(str(upgraded_id))
            loadouts.append(
                [
                    cards_by_id[card_id]
                    for card_id in active_ids - unavailable
                    if card_id in cards_by_id
                ]
            )
        context.loadouts[target_id] = loadouts
        return loadouts

    @staticmethod
    def _publicly_unavailable_card_ids(hero: Hero) -> set[str]:
        """Use only faceup table facts to exclude cards already spent this round."""
        visible_cards = [
            *hero.played_cards,
            *hero.discard_pile,
            hero.current_turn_card,
            hero.extra_turn_card,
        ]
        return {str(card.id) for card in visible_cards if card is not None and not card.is_facedown}

    def _card_can_dodge_before_attack(
        self,
        state: GameState,
        attacker: Hero,
        attack_initiative: int,
        candidate: Card,
        source_id: str,
        target_id: str,
        target_hero: Hero,
        attack_range: int,
    ) -> bool:
        """Model escape through generic MOVEMENT actions only.

        Special movement or placement granted by individual card text is not
        interpreted here; doing so would require effect-specific simulation.
        """
        movement_base = None
        if candidate.primary_action == ActionType.MOVEMENT:
            movement_base = candidate.primary_action_value or 0
        elif ActionType.MOVEMENT in candidate.secondary_actions:
            movement_base = candidate.secondary_actions[ActionType.MOVEMENT]
        if movement_base is None:
            return False

        candidate_initiative = stats.get_computed_stat(
            state,
            target_hero.id,
            StatType.INITIATIVE,
            candidate.get_base_stat_value(StatType.INITIATIVE),
            performing_card=candidate,
        )
        if not self._initiative_resolves_before(
            state, target_hero, candidate_initiative, attacker, attack_initiative
        ):
            return False
        if not can_perform_action_on_card(state, target_id, ActionType.MOVEMENT, candidate):
            return False

        movement = stats.get_computed_stat(
            state,
            UnitID(target_id),
            StatType.MOVEMENT,
            movement_base,
            performing_card=candidate,
        )
        while (
            movement > 0
            and not state.validator.can_move(
                state,
                target_id,
                movement,
                context={"card": candidate},
                is_movement_action=True,
            ).allowed
        ):
            movement -= 1
        if movement <= 0:
            return False

        start = state.get_position(target_id)
        source_position = state.get_position(source_id)
        if start is None or source_position is None:
            return False
        destinations = find_reachable_hexes(
            state.board,
            start,
            movement,
            state=state,
            actor_id=target_id,
        )
        topology = get_topology_service()
        return any(
            topology.distance(
                source_position,
                destination,
                state,
                unit_ids=[source_id, target_id],
            )
            > attack_range
            for destination in destinations
        )

    @staticmethod
    def _initiative_resolves_before(
        state: GameState,
        first_hero: Hero,
        first_initiative: int,
        second_hero: Hero,
        second_initiative: int,
    ) -> bool:
        if first_initiative != second_initiative:
            if initiative_is_reversed(state):
                return first_initiative < second_initiative
            return first_initiative > second_initiative
        return (
            first_hero.team == state.tie_breaker_team and second_hero.team != state.tie_breaker_team
        )

    # --- resolution --------------------------------------------------------
    def choose_input(
        self,
        state: GameState,
        request: InputRequest,
        *,
        owned_hero_ids: frozenset[str] | None = None,
        decision_owner_hero_id: str | None = None,
    ) -> Any:
        # The driver passes ownership uniformly; heuristic selection does not use it.
        rt = request.request_type.value
        opts = list(request.options)

        if rt == "UPGRADE_PHASE":
            return self._choose_upgrade(state, request)

        if not opts:
            return "SKIP" if request.can_skip else None

        if (
            self._tried(request)
            and request.prompt != _PIECE_PROMPT
            and self._rng.random() < _OPTION_EXPLORATION
        ):
            # Keep the other modes in the games the nets learn from: what a
            # mode prepares (a turret, a token) shows only later (05/12).
            return selection_value(self._rng.choice(opts))
        if rt in ("SELECT_UNIT", "SELECT_ENEMY", "SELECT_UNIT_OR_TOKEN", "SELECT_NUMBER") or (
            _names_a_color(request)
        ):
            # Equal targets (a hero and a minion score the same), "choose one"
            # modes and named colors break at random, not by list order (the
            # first color, BLUE, was named 270 times in 270, 06/12).
            best = max(
                opts, key=lambda o: (self.score_option(state, request, o), self._rng.random())
            )
        else:
            best = max(opts, key=lambda o: self.score_option(state, request, o))
        if request.can_skip and self.score_option(state, request, best) < 0:
            # Every option hurts (an ally's token to clear): taking none is
            # better. Tali cleared Widget's Pyro, game 4aa7a270ccab (05/12).
            return "SKIP"
        return selection_value(best)

    def score_option(self, state: GameState, request: InputRequest, option: Any) -> float:
        """Static desirability of an input ``option`` (higher = better).

        Public so the search layer can reuse it as an expansion prior. Mirrors
        the per-request-type ranking used by :meth:`choose_input`. Pure and
        side-effect free.
        """
        rt = request.request_type.value

        if rt == "CHOOSE_ACTION":
            return self._action_score(state, request, option)

        if rt in ("SELECT_UNIT", "SELECT_ENEMY", "SELECT_UNIT_OR_TOKEN"):
            team = self._acting_team(state, request)
            if request.prompt.startswith(_CLEAR_PROMPT):
                return _clear_score(state, str(option.id), team)
            if self._tried(request):
                return self._option_trials(state, request).get(str(option.id), 0.0)
            if all(self._unit_team(state, str(o.id)) == team for o in request.options):
                # Only allies on offer (one who may retrieve a card, one to
                # swap with): helping beats skipping, which the -5 below made
                # win (Tali, Snorri, sweep of 05/12).
                return 1.0
            score = self._unit_score(state, option, team)
            if (
                score == 0.0
                and state.get_unit(UnitID(str(option.id))) is None
                and self._pick_closes_the_text(state, request, str(option.id))
            ):
                # A token (no team, so 0) that leaves the rest of the card
                # nothing to do: Phantasmal Warrior drew an Illusion that
                # reaches no hero and attacked nobody in 54 of 114 plays (06/12).
                return -0.5
            return score

        if rt in ("SELECT_HEX", "MOVEMENT_HEX", "FAST_TRAVEL_DESTINATION", "CHOOSE_RESPAWN_HEX"):
            team = self._acting_team(state, request)
            memo = self._mover_memo
            if memo is not None and memo[0] is request and memo[1] is state:
                mover = memo[2]
            else:
                mover = _hex_mover(state, rt)
                self._mover_memo = (request, state, mover)
            mover_hero = state.hero_owner_id(mover) if mover else None
            if (
                request.can_skip
                and mover_hero == str(request.player_id)
                and self._unit_team(state, str(state.current_actor_id)) not in (None, team)
            ):
                # A move an enemy's card offers you: it is there for them
                # (Rowenna's Throw the Gauntlet pays her 2 coins); the bots
                # always took it, ~7 coins a game for her (sweep of 05/12).
                return -1.0
            threats = (
                self._request_threats(state, request, mover_hero)
                if mover_hero == str(request.player_id)
                else None
            )
            return self._hex_score(
                state, option, team, self._request_enemies(state, request, team), threats
            )

        if self._tried(request):
            return self._option_trials(state, request).get(str(option.id), 0.0)

        if _names_a_color(request):
            return _color_score(state, self._acting_team(state, request), str(option.id))

        if rt == "SELECT_NUMBER":
            if "raw" in option.metadata:
                # A labelled "choose one" mode, not tried: its number is just
                # its position, so no mode is preferred (ties break at random).
                return 0.0
            # An amount (push/move/repeat): more is usually better.
            return float(_as_int(selection_value(option)))

        if rt in ("DEFENSE_CARD", "SELECT_CARD_OR_PASS"):
            return self._defense_score(state, request, option)

        if rt == "SELECT_CARD" and _in_discard(state, request.player_id, str(option.id)):
            # A card back from the discard pile (retrieved, or performed):
            # unscored, skipping tied with it (Tali, Misa, Brogan, Wuk,
            # Ursafar, Garrus in the sweep of 05/12).
            return 1.0

        if rt == "CHOOSE_RESPAWN":
            # Back on the board beats waiting a turn off it.
            return 1.0 if option.id == "RESPAWN" else 0.0

        if rt == "CONFIRM_PASSIVE":
            # The optional part of the card the hero chose to play (a passive,
            # NebKher's laugh): saying no wastes it. Unscored, the search broke
            # the tie on noise and NebKher played Diabolical Laughter without
            # laughing (game 8ea6a1597695, 05/12).
            return 1.0 if option.id == "YES" else 0.0

        # Default: no preference between concrete options.
        return 0.0

    def _pick_closes_the_text(
        self, state: GameState, request: InputRequest, option_id: str
    ) -> bool:
        """At action time: whether picking ``option_id`` leaves the rest of the
        card nothing to do (a mandatory step with nothing to choose), read on
        copies of the steps waiting under the pending one, as planning reads
        the whole text (``_walk_text``)."""
        stack = state.execution_stack
        key = getattr(stack[-1], "output_key", None) if stack else None
        hero = state.get_hero(HeroID(str(request.player_id)))
        card = state.get_performing_card(str(hero.id)) if hero is not None else None
        if not key or hero is None or card is None:
            return False
        rest = [step.model_copy(deep=True) for step in reversed(stack[:-1])][:_PICK_LOOKAHEAD]
        try:
            ctx = {**state.execution_context, key: option_id}
            return _walk_text(self, state, hero, card, rest, 0, ctx, None, None) is False
        except Exception:  # ponytail: an engine error keeps the plain score, never a crash
            return False

    def _tried(self, request: InputRequest) -> bool:
        """Choices whose options say nothing by themselves: a labelled "choose
        one" mode (its number is a position) or which prepared spell to cast."""
        if not self._try_options or len(request.options) < 2:
            return False
        rt = request.request_type.value
        if rt == "SELECT_NUMBER":
            return all("raw" in o.metadata for o in request.options)
        if rt == "SELECT_UNIT":
            return request.prompt == _PIECE_PROMPT
        return rt == "SELECT_CARD" and request.prompt == _CAST_SPELL_PROMPT

    def _option_trials(self, state: GameState, request: InputRequest) -> dict[str, float]:
        """Each option played out on a copy until the hero's action ends (its
        own later choices by the rule of thumb, which does not try options),
        scored by what the action did, in the search's material units: lives,
        gold, minions defeated (not those a wave push clears off the board,
        which material read as a loss: killing the last enemy minion scored
        below moving), plus how much closer to the fight the hero got. Rapid
        Redeployment's "defeat a minion adjacent" beats "move and place the
        Turret"; between two modes that only prepare something, a tie (05/12)."""
        memo = self._trials_memo
        if memo is not None and memo[0] is request and memo[1] is state:
            return cast(dict[str, float], memo[2])
        scores = {str(o.id): 0.0 for o in request.options}
        hero = state.get_hero(HeroID(str(request.player_id)))
        if (
            hero is not None
            and hero.team is not None
            and request.prompt == _PIECE_PROMPT
            and state.execution_context.get("current_action_type") == ActionType.ATTACK
        ):
            # An attack is read from the board: with no target, it does nothing
            # from any piece, and trying each on a copy only costs time.
            scores = {str(o.id): self._piece_choice_score(state, o, hero) for o in request.options}
            self._trials_memo = (request, state, scores)
            return scores
        if hero is not None and hero.team is not None:
            scores = {str(o.id): _play_out(self, state, request, o, hero) for o in request.options}
        self._trials_memo = (request, state, scores)
        return scores

    # --- scoring -----------------------------------------------------------
    def _defense_score(self, state: GameState, request: InputRequest, option: Any) -> float:
        """Not blocking (passing, or a card below the attack) means defeat, so
        block with the card that covers the attack with the least to spare and
        keep the stronger ones. A card that cannot block is worse than passing:
        the hero falls either way and the card is gone. Whether to keep a card
        for a later turn (fast travel, a second attacker, respawn) is left to
        the search."""
        if option.id == "PASS":
            return 0.0
        value = _as_int(option.metadata.get("defense_value", 0))
        needed = request.context.get("defense_needed")
        blocks = self._rehearsed_defense(state, request).get(str(option.id))
        if blocks is not None:
            # A defense with text (Tigerclaw's Dodge blocks a ranged attack,
            # Razzle's Crowd Control gains +2 a nearby piece): its printed
            # number says little, so it was played on a copy. Read by the
            # number, Tigerclaw passed and died holding the block in 48 of 190
            # deaths, Razzle in 73 of 224 (sweep of 05/12).
            if not blocks:
                return -1.0
            spare = value - needed if isinstance(needed, int) and value >= needed else 0
            return 10.0 - 0.5 * spare
        if not isinstance(needed, int):
            return float(value)
        if value < needed:
            return -1.0
        return 10.0 - 0.5 * (value - needed)

    def _rehearsed_defense(self, state: GameState, request: InputRequest) -> dict[str, bool]:
        """Whether each defense card with text blocks this attack, played on a
        copy up to the combat's resolution. Cards without text are left out."""
        memo = self._defense_memo
        if memo is not None and memo[0] is request and memo[1] is state:
            return cast(dict[str, bool], memo[2])
        out: dict[str, bool] = {}
        hero = state.get_hero(HeroID(str(request.player_id)))
        for option in request.options if hero is not None else []:
            card = _hero_card(hero, option.id) if hero is not None else None
            if card is None or card.current_primary_action not in (
                ActionType.DEFENSE,
                ActionType.DEFENSE_SKILL,
            ):
                continue
            blocks = _rehearse_defense(state, request, option)
            if blocks is not None:
                out[str(option.id)] = blocks
        self._defense_memo = (request, state, out)
        return out

    def _action_priority(self, option: Any) -> float:
        return _ACTION_PRIORITY.get(option.metadata.get("type"), 0)

    def _action_score(self, state: GameState, request: InputRequest, option: Any) -> float:
        fallback = float(self._action_priority(option))
        action = option.metadata.get("type")
        if action == ActionType.SKILL and self._live_hints and state.round == 1:
            hero = state.get_hero(HeroID(str(state.current_actor_id or request.player_id)))
            card = hero.current_turn_card if hero else None
            if card is not None and card.id in _LIVE_OPENING_CARD_IDS:
                return fallback + _LIVE_OPENING_BONUS
        if action == ActionType.CLEAR:
            actor = str(state.current_actor_id or request.player_id)
            team = self._acting_team(state, request)
            return fallback if _enemy_token_in_reach(state, actor, team) else -1.0
        if action not in (ActionType.MOVEMENT, ActionType.FAST_TRAVEL, ActionType.ATTACK):
            return fallback

        try:
            actor_id = str(state.current_actor_id or request.player_id)
            board_actor_id = state.resolve_board_actor(actor_id)
            hero = state.get_hero(HeroID(actor_id))
        except (AttributeError, KeyError, TypeError, ValueError):
            return fallback
        if hero is None or hero.current_turn_card is None:
            return fallback
        # A multi-piece hero (Razzle) picks the acting piece after the action:
        # the action is worth what its best piece makes of it. Scored at the
        # flat priority instead, any skill beat moving out of base (05/12).
        pieces = [board_actor_id]
        if hero.is_multi_piece and board_actor_id == actor_id:
            pieces = list(state.get_piece_ids(actor_id))
        return max(
            (
                self._piece_action_score(state, request, option, action, actor_id, piece, hero)
                for piece in pieces
            ),
            default=fallback,
        )

    def _piece_choice_score(self, state: GameState, option: Any, hero: Hero) -> float:
        """Which of Razzle's pieces attacks: the best target it can hit (0 with
        none). Drawn at random, 18 of 38 attacks with several pieces went to a
        piece with nothing to hit (sweep of 05/12). Other actions are tried on
        a copy instead (``_option_trials``)."""
        card = hero.current_turn_card
        if card is None or hero.team is None:
            return 0.0
        primary = card.current_primary_action == ActionType.ATTACK
        try:
            reach = compute_card_stats(state, UnitID(str(hero.id)), card).range
        except (AttributeError, KeyError, TypeError, ValueError):
            return 0.0
        pairs = self._legal_attack_targets(state, hero, card, reach, text=primary)
        return max(
            (self._unit_id_score(state, t, hero.team) for s, t in pairs if s == str(option.id)),
            default=0.0,
        )

    def _piece_action_score(
        self,
        state: GameState,
        request: InputRequest,
        option: Any,
        action: Any,
        actor_id: str,
        board_actor_id: str,
        hero: Hero,
    ) -> float:
        fallback = float(self._action_priority(option))
        try:
            current = state.get_position(board_actor_id)
            actor = state.get_unit(UnitID(board_actor_id))
        except (AttributeError, KeyError, TypeError, ValueError):
            return fallback
        if current is None or actor is None or hero.current_turn_card is None:
            return fallback

        if action == ActionType.ATTACK:
            return self._basic_attack_score(state, option, actor_id, board_actor_id, fallback)

        team = actor.team
        if team is None:
            return fallback
        threats = self._request_threats(state, request, actor_id)
        current_score = self._position_score(state, current, team, threats=threats)
        if current_score is None:
            return fallback

        if action == ActionType.MOVEMENT:
            movement = _strict_nonnegative_int(option.metadata.get("value"))
            if movement is None:
                return fallback
            try:
                destinations = list(
                    find_reachable_hexes(
                        board=state.board,
                        start=current,
                        max_steps=movement,
                        state=state,
                        actor_id=board_actor_id,
                        topology_unit_ids=[board_actor_id],
                    )
                )
            except (AttributeError, KeyError, TypeError, ValueError):
                return fallback
        else:
            destination_filter = FastTravelDestinationFilter(unit_id=board_actor_id)
            context = state.execution_context
            try:
                destinations = destination_filter.destinations(state, context)
            except (AttributeError, KeyError, TypeError, ValueError):
                return fallback

        enemies = self._request_enemies(state, request, team)
        scores = [
            self._position_score(state, destination, team, enemies, threats)
            for destination in destinations
        ]
        legal_scores = [score for score in scores if score is not None]
        if not legal_scores:
            return fallback
        gain = max(legal_scores) - current_score
        positional_score = _POSITIONAL_ACTION_BASELINE + gain / _POSITIONAL_GAIN_SCALE
        if (
            self._live_hints
            and gain > 0
            and not self._engaged(state, hero, state.get_positions(str(hero.id)))
        ):
            # Away from the fight, a move that gets the hero anywhere closer
            # (toward the enemy throne or the nearest enemy) beats a skill.
            score = float(_ACTION_PRIORITY[ActionType.SKILL]) + gain / _POSITIONAL_GAIN_SCALE
        else:
            score = min(positional_score, _POSITIONAL_ACTION_CEILING)
        if (
            action == ActionType.MOVEMENT
            and self._live_hints
            and self._fast_travel_beats_walking(
                state, request, hero.current_turn_card, current, destinations, enemies
            )
        ):
            score -= _LIVE_FAST_TRAVEL_BONUS
        return score

    def _fast_travel_beats_walking(
        self,
        state: GameState,
        request: InputRequest,
        card: Card,
        current: Any,
        destinations: list[Any],
        enemies: list[Any],
    ) -> bool:
        if not any(option.id == ActionType.FAST_TRAVEL.value for option in request.options):
            return False
        if card.current_primary_action == ActionType.MOVEMENT and (
            card.current_effect_id or card.effect_id
        ):
            return False
        board = state.board
        here = board.get_zone_for_hex(current)
        enemy_zones = {board.get_zone_for_hex(position) for position in enemies} - {None, here}
        return not any(board.get_zone_for_hex(d) in enemy_zones for d in destinations)

    def _basic_attack_score(
        self,
        state: GameState,
        option: Any,
        actor_id: str,
        board_actor_id: str,
        fallback: float,
    ) -> float:
        hero = state.get_hero(HeroID(actor_id))
        card = hero.current_turn_card if hero else None
        attack_value = _strict_nonnegative_int(option.metadata.get("value"))
        if card is None or attack_value is None:
            return fallback
        is_primary_attack = card.current_primary_action == ActionType.ATTACK
        has_card_text = is_primary_attack and bool(card.current_effect_id or card.effect_id)
        if not is_primary_attack and ActionType.ATTACK not in card.current_secondary_actions:
            return fallback

        source = state.get_unit(UnitID(board_actor_id))
        if source is None or source.team is None:
            return fallback
        try:
            range_value = compute_card_stats(state, UnitID(actor_id), card).range
        except (AttributeError, KeyError, TypeError, ValueError):
            return fallback

        target_scores: list[float] = []
        for color, enemy_team in state.teams.items():
            if color == source.team:
                continue
            for unit in [*enemy_team.heroes, *enemy_team.minions]:
                for target_id in state.get_piece_ids(str(unit.id)) or [str(unit.id)]:
                    target = state.get_unit(UnitID(target_id))
                    if target is not None and validate_target(
                        source, target, ActionType.ATTACK, state, range_value
                    ):
                        target_scores.append(self._unit_id_score(state, target_id, source.team))

        if not target_scores:
            # Nothing to hit from here: the attack would end the turn like a
            # hold, unless its text moves first (Combat Reflexes: "Before the
            # attack: You may move 1 space"), read as planning reads it. Without
            # this the card planned as an attack walked instead, 75 of 209 plays.
            if has_card_text and hero is not None and _text_open(self, state, hero, card):
                return fallback
            return float(_ACTION_PRIORITY[ActionType.HOLD])
        if has_card_text:
            return fallback
        return fallback + attack_value / 10.0 + max(target_scores) / 10.0

    def _acting_team(self, state: GameState, request: InputRequest) -> TeamColor:
        for uid in (request.player_id, state.current_actor_id):
            if not uid:
                continue
            hero = state.get_hero(HeroID(str(uid)))
            if hero is not None and hero.team is not None:
                return hero.team
        return TeamColor.RED

    def _unit_score(self, state: GameState, option: Any, team: TeamColor) -> float:
        return self._unit_id_score(state, option.id, team)

    def _unit_id_score(self, state: GameState, uid: str, team: TeamColor) -> float:
        ut = self._unit_team(state, uid)
        if ut is None:
            return 0.0
        enemy = ut != team
        if not enemy:
            return -5.0
        # A hero and a minion are worth the same here: which one matters more
        # (a kill, or the minion count that decides the push) is left to the
        # search and to training, not written into the rule of thumb.
        positions = state.get_positions(uid)
        in_battle = any(
            loc in state.board.zones[z].hexes
            for loc in positions
            for z in state.battle_zones.values()
        )
        return 10.0 + (2.0 if in_battle else 0.0)

    def _request_enemies(
        self, state: GameState, request: InputRequest, team: TeamColor
    ) -> list[Any]:
        """``_enemy_positions`` once per pending request: scored hex by hex, it
        was asked again for every option of the same state (16% of a search
        simulation). While a request is pending its state does not change."""
        memo = self._enemies_memo
        if memo is not None and memo[0] is request and memo[1] is state and memo[2] == team:
            return cast(list[Any], memo[3])
        enemies = self._enemy_positions(state, team)
        self._enemies_memo = (request, state, team, enemies)
        return enemies

    def _hex_score(
        self,
        state: GameState,
        option: Any,
        team: TeamColor,
        enemies: list[Any] | None = None,
        threats: list[tuple[list[Any], int]] | None = None,
    ) -> float:
        hexd = option.metadata.get("hex")
        if hexd is None:
            return 0.0
        try:
            destination = Hex.model_validate(hexd)
        except (TypeError, ValueError):
            return 0.0
        return self._position_score(state, destination, team, enemies, threats) or 0.0

    def _request_threats(
        self, state: GameState, request: InputRequest, hero_id: str | None
    ) -> list[tuple[list[Any], int]]:
        """``_threats`` once per pending request (scored destination by destination)."""
        memo = self._threats_memo
        if memo is not None and memo[0] is request and memo[1] is state and memo[2] == hero_id:
            return cast(list[tuple[list[Any], int]], memo[3])
        hero = state.get_hero(HeroID(hero_id)) if hero_id else None
        threats = _threats(state, hero) if hero is not None else []
        self._threats_memo = (request, state, hero_id, threats)
        return threats

    def _position_score(
        self,
        state: GameState,
        destination: Hex,
        team: TeamColor,
        enemies: list[Any] | None = None,
        threats: list[tuple[list[Any], int]] | None = None,
    ) -> float | None:
        """``enemies``: ``_enemy_positions(state, team)``, when scoring many
        destinations of one state. ``threats``: ``_threats`` for the hero who
        would stand there (the exposure penalty)."""
        zid = self._zone_of(state, destination)
        if zid is None:
            return None
        # Coarse signal: how many zones this hex is from where the fight is
        # (the battle zone holding the wave). It used to count zones toward the
        # enemy throne, which parked heroes in the enemy base with nothing to do.
        from_fight = _battle_zone_distances(state).get(zid, len(state.board.zones))

        # Intra-zone placement gradient: prefer landing closer to the nearest
        # enemy so the agent closes distance to fight instead of stalling. This
        # matters for BOTH ordinary movement and fast travel — fast travel picks
        # a better zone (and may free up movement steps), but *placement within*
        # that zone is still critical, so we never discard this term. Raw cube
        # distance ignores terrain, so it stays a sub-unit tie-breaker: the
        # zone-push term (x10) dominates and it never trades a better zone for a
        # few hexes. Adjacent -> ~1.0 pull; distances of ten or more -> no pull.
        if enemies is None:
            enemies = self._enemy_positions(state, team)
        approach = 0.0
        if enemies:
            topology = get_topology_service()
            nearest = min(topology.distance(destination, e, state) for e in enemies)
            approach = max(0.0, 1.0 - nearest / 10.0)

        # Kept non-negative: a destination must outscore skipping the move
        # (an option the prior scores 0), which a negative score did not.
        # The exposure penalty is the exception: there, not moving is better.
        exposed = 0
        if threats:
            topology = get_topology_service()
            exposed = sum(
                1
                for positions, reach in threats
                if any(topology.distance(p, destination, state) <= reach for p in positions)
            )
        return (
            10.0 * float(len(state.board.zones) - from_fight)
            + approach
            - (_EXPOSURE_PENALTY * exposed)
        )

    def _choose_upgrade(self, state: GameState, request: InputRequest) -> Any:
        """Which color to upgrade and which card of its pair to take (the other
        becomes an item). Always the first card of the attack color, it was:
        half the tier II/III cards never played, Misa kept an attack-3 card
        (28.5% of her games won; 49.5% with the stronger one), Arien and
        Ursafar kept items that carried them (sweep of 05/12). With
        ``try_upgrades`` each option plays the next round on a copy and the
        one that comes out ahead in lives wins (Jonathan's choice, 05/12);
        otherwise, and on ties, a draw among the options."""
        players = request.context.get("players", {})
        for hid, info in players.items():
            if info.get("remaining", 0) > 0 and info.get("options"):
                choices = [
                    card_id
                    for group in info["options"]
                    for card_id in (
                        group.get("pair") or [d["id"] for d in group.get("card_details", [])]
                    )
                ]
                if not choices:
                    continue
                hero = state.get_hero(HeroID(hid))
                self.upgrade_scores = None
                if self._try_upgrades and len(choices) > 1 and hero is not None and hero.team:
                    scores = {c: _upgrade_trial(self, state, request, hero, c) for c in choices}
                    self.upgrade_scores = (hid, scores)
                    best = max(scores.values())
                    choices = [c for c in choices if scores[c] == best]
                return {"hero_id": hid, "card_id": self._rng.choice(choices)}
        return None


_BATTLE_DISTANCE_CACHE: dict[tuple[str, frozenset[str]], dict[str, int]] = {}


def _engine_offered_actions(state: GameState, hero: Hero, card: Card) -> set[ActionType] | None:
    """What the engine's card menu would offer for ``card`` if ``hero`` played
    it in this position: the menu's own dry run of every attack and skill (the
    rule that an action whose first choice has nothing to pick is not
    offered). None when it cannot be asked (hero off the board, engine error):
    the quick checks then decide."""
    if not state.has_board_presence(str(hero.id)):
        return None
    from goa2.engine.probe import clone_state
    from goa2.engine.steps.cards import ResolveCardStep

    trial = clone_state(state)
    trial_hero = trial.get_hero(hero.id)
    if trial_hero is None:
        return None
    trial_hero.current_turn_card = card.model_copy(deep=True)
    trial.current_actor_id = trial_hero.id
    try:
        result = ResolveCardStep(hero_id=str(trial_hero.id)).resolve(trial, trial.execution_context)
    except Exception:  # ponytail: an engine error keeps the quick checks, never a crash
        return None
    request = result.input_request
    if request is None:
        return set()
    names = {str(option.id) for option in request.options}
    return {action for action in ActionType if action.name in names}


# Per effect id, learned from its steps the first time: False once known to
# have no attack target rules / no performed copy, so it is not built again.
_TARGET_RULE_EFFECTS: dict[str, bool] = {}
_COPY_EFFECTS: dict[str, bool] = {}
_PLAIN_TEXT_EFFECTS: dict[str, bool] = {}


def _range_bound(filters: list[Any]) -> int | None:
    from goa2.engine.filters import RangeFilter

    bounds = [
        f.max_range
        for f in filters
        if isinstance(f, RangeFilter)
        and f.max_range is not None
        and f.max_range_key is None
        and f.origin_id is None
        and f.origin_key is None
        and f.origin_hex_key is None
    ]
    return min(bounds) if bounds else None


def _card_steps(state: GameState, hero: Hero, card: Card) -> list[Any] | None:
    from goa2.engine.effects import CardEffectRegistry

    effect = CardEffectRegistry.get_for_card(card)
    if effect is None:
        return None
    try:
        return effect.get_steps_with_stats(
            state, hero, card, compute_card_stats(state, UnitID(str(hero.id)), card)
        )
    except Exception:  # ponytail: a text that only builds mid-turn keeps the plain range check
        return None


def _attack_target_rules(state: GameState, hero: Hero, card: Card) -> list[list[Any]] | None:
    """The target filters of each attack in the card's text: its own extra ones
    (Snipe: exactly at maximum range and in a straight line), or those of the
    card's first choice when that picks the attack's target (Blink Strike: an
    adjacent enemy with an empty space behind it). A target is legal if it
    passes any one attack's. None: nothing to add to the range check."""
    key = card.current_effect_id
    if key is None or _TARGET_RULE_EFFECTS.get(key) is False:
        return None
    steps = _card_steps(state, hero, card)
    if steps is None:
        return None
    from goa2.domain.models.enums import TargetType
    from goa2.engine.steps import AttackSequenceStep, SelectStep

    first = steps[0] if steps else None
    rules: list[list[Any]] = []
    for step in steps:
        if not isinstance(step, AttackSequenceStep):
            continue
        if step.target_id_key is None:
            rules.append(list(step.target_filters))
        elif (
            isinstance(first, SelectStep)
            and first.target_type == TargetType.UNIT
            and first.output_key == step.target_id_key
        ):
            rules.append(list(first.filters))
        else:
            rules.append([])  # picked some other way: the range check stands
    has_rules = bool(rules) and all(rules)
    _TARGET_RULE_EFFECTS[key] = has_rules
    return rules if has_rules else None


def _text_open(
    agent: HeuristicAgent,
    state: GameState,
    hero: Hero,
    card: Card,
    spells_out: list[Card] | None = None,
) -> bool | None:
    """Whether the card's text has something to do here: the engine menu's dry
    run (goa2.engine.probe) read on the live position without copying the
    game. The text is walked to its first decision (open) or to a mandatory
    choice with nothing to pick (closed); each "choose one" mode is walked on
    its own (open if any mode is), a spell school is open if a prepared spell
    is, and an attack after "you may move" needs a target within reach of the
    move. A step that changes the game counts as open. ``spells_out`` gets the
    castable spells. None: the text could not be built, or it adds nothing to
    the quick checks (it opens with a plain attack or an action)."""
    key = card.current_effect_id
    skill = card.current_primary_action in (ActionType.SKILL, ActionType.DEFENSE_SKILL)
    if key is None or (_PLAIN_TEXT_EFFECTS.get(key) and not skill):
        return None
    steps = _card_steps(state, hero, card)
    if steps is None:
        return None
    if steps:
        _PLAIN_TEXT_EFFECTS[key] = _opens_plainly(steps[0])
        if _PLAIN_TEXT_EFFECTS[key]:
            return False if skill and _skill_changes_nothing(state, hero, steps) else None
    saved = state.current_actor_id
    state.current_actor_id = hero.id  # choices measure from the actor, as in play
    try:
        from goa2.engine.steps.phases import push_action_context

        ctx: dict[str, Any] = {}
        action = card.current_primary_action
        if action is not None:
            # as the engine sets it: target choices then apply attack immunity
            push_action_context(
                ctx,
                action_type=ActionType.SKILL if action == ActionType.DEFENSE_SKILL else action,
                card_id=card.id,
                card_owner_id=str(hero.id),
            )
        return _walk_text(agent, state, hero, card, steps, 0, ctx, spells_out, None)
    except Exception:  # ponytail: an engine error keeps the quick checks, never a crash
        return None
    finally:
        state.current_actor_id = saved


def _opens_plainly(step: Any) -> bool:
    """A text that opens with an attack with no extra target rules (the range
    check says it all) or with an action that is no choice (always open)."""
    from goa2.engine.steps import (
        AttackSequenceStep,
        CastSpellStep,
        CheckContextConditionStep,
        CountStep,
        MultiSelectStep,
        PerformPrimaryActionStep,
        SelectStep,
        SetContextFlagStep,
    )

    if step.active_if_key or step.skip_if_key:
        return False
    if isinstance(step, AttackSequenceStep):
        return step.target_id_key is None and not step.target_filters
    return not isinstance(
        step,
        SelectStep
        | MultiSelectStep
        | CastSpellStep
        | PerformPrimaryActionStep
        | SetContextFlagStep
        | CheckContextConditionStep
        | CountStep,  # a count only feeds a condition (Blend Into Shadows: terrain beside)
    )


def _walk_text(
    agent: HeuristicAgent,
    state: GameState,
    hero: Hero,
    card: Card,
    steps: list[Any],
    start: int,
    ctx: dict[str, Any],
    spells_out: list[Card] | None,
    reach: int | None,
) -> bool:
    """``reach``: a "you may move" choice was passed, moving up to this far."""
    from goa2.domain.models.enums import TargetType
    from goa2.engine.steps import (
        AttackSequenceStep,
        CastSpellStep,
        CheckContextConditionStep,
        CountStep,
        MultiSelectStep,
        PerformPrimaryActionStep,
        SelectStep,
        SetContextFlagStep,
    )

    for i in range(start, len(steps)):
        step = steps[i]
        if step.should_skip(ctx):
            continue
        if isinstance(step, SetContextFlagStep | CheckContextConditionStep | CountStep):
            step.resolve(state, ctx)  # they only write the context
            continue
        if isinstance(step, AttackSequenceStep):
            if step.target_id_key is not None:
                return True  # its target was picked by an earlier choice
            return bool(agent._step_attack_targets(state, hero, card, step, reach or 0, ctx))
        if reach is not None:
            return True  # after the move comes something other than an attack
        if (
            isinstance(step, SelectStep)
            and step.target_type == TargetType.NUMBER
            and step.number_labels
            and step.number_options
        ):
            return any(
                _walk_text(
                    agent,
                    state,
                    hero,
                    card,
                    steps,
                    i + 1,
                    {**ctx, step.output_key: n},
                    spells_out,
                    None,
                )
                for n in step.number_options
            )
        if (
            isinstance(step, SelectStep)
            and step.target_type == TargetType.HEX
            and not step.is_mandatory
            and (bound := _range_bound(step.filters)) is not None
        ):
            # "You may move": it never closes the text; only how far it reaches
            # matters (bounded by its range rule, without listing the board).
            reach = bound
            continue
        if isinstance(step, SelectStep | MultiSelectStep):
            result = step.model_copy(deep=True).resolve(state, ctx)
            if result.abort_action:
                return False
            options = result.input_request.options if result.input_request else []
            if not (result.requires_input and options):
                continue  # nothing to pick and optional, or picked by itself
            if (
                isinstance(step, SelectStep)
                and step.target_type in (TargetType.UNIT, TargetType.UNIT_OR_TOKEN)
                and step.output_key
            ):
                # Read on with each pick: what comes next may need it
                # (Phantasmal Warrior: an Illusion in range, then a space next
                # to an enemy hero it can reach). Stopping at the first choice
                # played the card with no attack in 81 of 355 attack turns.
                return any(
                    _walk_text(
                        agent,
                        state,
                        hero,
                        card,
                        steps,
                        i + 1,
                        {**ctx, step.output_key: str(o.id)},
                        spells_out,
                        reach,
                    )
                    for o in options
                )
            if getattr(step, "target_type", None) != TargetType.HEX:
                return True
            positions = state.get_positions(str(hero.id))
            topology = get_topology_service()
            hexes = [Hex.model_validate(o.metadata["hex"]) for o in options if "hex" in o.metadata]
            reach = int(
                max((topology.distance(p, h, state) for p in positions for h in hexes), default=0)
            )
            continue
        if isinstance(step, CastSpellStep):
            castable = agent._castable_spells(state, hero, step)
            if spells_out is not None:
                spells_out.extend(castable)
            return bool(castable)
        if isinstance(step, PerformPrimaryActionStep):
            performed = _hero_card(hero, ctx.get(step.card_key))
            if performed is None:
                continue  # no card to perform: does nothing
            performed_action = performed.current_primary_action
            if performed_action == ActionType.ATTACK:
                # with no target, only Clear in its place (when there is something to clear)
                performed_range = compute_card_stats(state, UnitID(str(hero.id)), performed).range
                return bool(
                    agent._legal_attack_targets(state, hero, performed, performed_range, text=True)
                    or step._replacement_action(
                        state, ctx, str(hero.id), performed, performed_action
                    )
                )
            if performed_action != ActionType.SKILL:
                return True
            return _text_open(agent, state, hero, performed) is not False
        if card.current_primary_action == ActionType.ATTACK:
            continue  # on an attack card the attack is the point: read on to it
        return True  # a skill that changes the game does something
    # Read to the end: a skill whose every step stayed off ("If you are
    # adjacent to terrain", "If enraged") does nothing here. Tigerclaw's Blend
    # Into Shadows away from terrain played as a skill in 141 of 310 plays.
    if reach is not None or card.current_primary_action not in (
        ActionType.SKILL,
        ActionType.DEFENSE_SKILL,
    ):
        return True
    return _enemies_may_open(state, hero, card)


def _enraged(state: GameState, hero: Hero, card: Card) -> bool:
    from goa2.scripts.ursafar_effects import is_enraged

    return is_enraged(state, hero)


def _rune_active(state: GameState, hero: Hero, card: Card) -> bool:
    from goa2.scripts.snorri_effects import active_runes

    return bool(active_runes(state, card, {}))


# Skills whose condition hangs on enemy heroes, who act and move before this
# hero does: read off now, they may well be on by its turn (Jonathan's choice,
# 06/12; read "now", Dodger lost ~6 points and Whisper ~4). The value is the
# hero's own part of the condition, which no enemy changes. Conditions on the
# hero itself, its allies or minions stay read as they are now.
_ENEMY_CONDITION_SKILLS: dict[str, Callable[[GameState, Hero, Card], bool] | None] = {
    "death_seeker": None,  # an enemy hero in radius with a discarded card
    "death_trap": None,  # an enemy hero beside an empty spawn point
    "dark_ritual": None,  # empty spawn points: minions the enemies defeat
    "darker_ritual": None,
    "darkest_ritual": None,
    "necromancy": None,  # a friendly minion the enemies defeated
    "necromastery": None,
    "make_a_stand": None,  # two enemy heroes in radius
    "hold_ground": None,
    "battle_ready": None,
    "close_support": None,  # an enemy hero beside a friendly minion
    "covering_fire": None,
    "decoy": None,  # an enemy hero beside 3+ obstacles (or a minion in radius)
    "true_grit": None,
    "die_hard": None,
    "devoted_followers": None,  # an enemy unit beside the hero
    "time_capsule": None,  # cards discarded this turn, by enemy attacks
    "sniff_out": _enraged,  # if enraged, an enemy hero in range
    "eyes_on_the_prey": _enraged,
    "apex_predator": _enraged,
    "runetrap": _rune_active,  # if a rune is active, an enemy hero in radius
    "runebomb": _rune_active,
}


def _enemies_may_open(state: GameState, hero: Hero, card: Card) -> bool:
    if card.id not in _ENEMY_CONDITION_SKILLS:
        return False
    own = _ENEMY_CONDITION_SKILLS[card.id]
    return own is None or own(state, hero, card)


# What a skill step can change, cheapest to compare first (a change usually
# shows early); logs, the stack and the context are bookkeeping.
_GAME_FIELDS = (
    "entity_locations",
    "active_effects",
    "markers",
    "misc_entities",
    "token_pool",
    "teams",
)


def _skill_changes_nothing(state: GameState, hero: Hero, steps: list[Any]) -> bool:
    """A skill text of automatic steps only, none of which changes the game here,
    tried one by one on a copy: Razzle's Crowd Control with a single piece
    removes nobody (05/12). Any choice, attack, condition, input or expansion
    counts as doing something."""
    from goa2.engine.probe import clone_state
    from goa2.engine.steps import AttackSequenceStep

    for step in steps:
        if isinstance(step, AttackSequenceStep) or not _opens_plainly(step):
            return False
        try:
            trial = clone_state(state)
            trial.current_actor_id = hero.id
            result = step.model_copy(deep=True).resolve(trial, {})
        except Exception:  # ponytail: an engine error keeps the old answer, never a crash
            return False
        if result.requires_input or result.new_steps or result.abort_action:
            return False
        if any(getattr(trial, field) != getattr(state, field) for field in _GAME_FIELDS):
            return False
    return True


def _hero_card(hero: Hero, card_id: Any) -> Card | None:
    """The hero's resolved, discarded or held card with this id."""
    if not card_id:
        return None
    return next(
        (
            c
            for c in [*hero.played_cards, *hero.discard_pile, *hero.hand]
            if c is not None and c.id == card_id
        ),
        None,
    )


def _copied_primary_card(state: GameState, hero: Hero, card: Card) -> Card | None:
    """The resolved card whose primary action this card's text performs (Reload!)."""
    key = card.current_effect_id
    if key is None or _COPY_EFFECTS.get(key) is False:
        return None
    steps = _card_steps(state, hero, card)
    if steps is None:
        return None
    from goa2.engine.steps import PerformPrimaryActionStep, SetContextFlagStep

    flags = {step.key: step.value for step in steps if isinstance(step, SetContextFlagStep)}
    copies = [step.card_key for step in steps if isinstance(step, PerformPrimaryActionStep)]
    _COPY_EFFECTS[key] = bool(copies)
    card_id = next((flags[k] for k in copies if flags.get(k)), None)
    return next(
        (c for c in [*hero.played_cards, *hero.discard_pile] if c is not None and c.id == card_id),
        None,
    )


_CAST_SPELL_PROMPT = "Choose a prepared spell to cast"  # goa2.engine.steps.spells
# Share of tried choices answered at random (choose_input only; the search's
# prior keeps the tried favourite).
_OPTION_EXPLORATION = 0.25


def _play_out(
    agent: HeuristicAgent, state: GameState, request: Any, option: Any, hero: Hero
) -> float:
    from goa2.domain.input import InputResponse
    from goa2.engine.probe import clone_state
    from goa2.engine.session import GameSession

    team = hero.team
    assert team is not None
    hero_id = str(hero.id)
    events: list[Any] = []
    where = state.get_positions(hero_id)
    threats = _threats(state, hero)
    start = max(
        (agent._position_score(state, p, team, threats=threats) or 0.0 for p in where),
        default=0.0,
    )
    inner = HeuristicAgent(seed=0, live_hints=agent._live_hints, try_options=False)
    try:
        trial = clone_state(state)
        session = GameSession(trial, create_rollback_snapshots=False)
        result = session.advance(
            InputResponse(request_id=request.id, selection=selection_value(option)),
            stop_before_step=_action_over,
        )
        events.extend(result.events or [])
        for _ in range(_PLAY_OUT_STEPS):
            pending = result.input_request
            if (
                pending is None
                or trial.current_actor_id != state.current_actor_id
                or (trial.round, trial.turn) != (state.round, state.turn)
            ):
                break
            owner = str(pending.player_id)
            answer = inner.choose_input(
                trial, pending, owned_hero_ids=frozenset({owner}), decision_owner_hero_id=owner
            )
            result = session.advance(
                InputResponse(request_id=pending.id, selection=answer),
                stop_before_step=_action_over,
            )
            events.extend(result.events or [])
    except Exception:  # ponytail: an engine error leaves the option unscored, never a crash
        return 0.0
    # Where the hero ended up, against the fight as it stood: a wave the
    # action pushed moves the fight, not the hero.
    there = trial.get_positions(hero_id)
    end = max(
        (agent._position_score(state, p, team, threats=threats) or 0.0 for p in there),
        default=start,
    )
    enemy = TeamColor.BLUE if team == TeamColor.RED else TeamColor.RED
    score = float(
        (trial.teams[team].life_counters - state.teams[team].life_counters)
        - (trial.teams[enemy].life_counters - state.teams[enemy].life_counters)
    )
    score += 0.1 * sum(
        (h_after.gold - h_before.gold) * (1 if color == team else -1)
        for color in (team, enemy)
        for h_before, h_after in zip(
            state.teams[color].heroes, trial.teams[color].heroes, strict=True
        )
    )
    for event in events:
        if event.event_type.value != "UNIT_DEFEATED" or not event.target_id:
            continue
        unit = state.get_unit(UnitID(str(event.target_id)))
        if isinstance(unit, Minion):  # heroes count through lives above
            score += 0.25 * unit.value * (1 if unit.team == enemy else -1)
    return score + (end - start) / _TRIAL_ZONE_SCALE


def _action_over(state: GameState, step: Any) -> bool:
    """Stop a play-out where the action ends: the turn's wrap-up (the wave,
    the next hero) is not what the option did, and cost most of the time."""
    return type(step).__name__ == "FinalizeHeroTurnStep"


def _at_combat(state: GameState, step: Any) -> bool:
    return type(step).__name__ == "ResolveCombatStep"


def _rehearse_defense(state: GameState, request: Any, option: Any) -> bool | None:
    """Play the defense card on a copy up to the combat's resolution, resolve
    just that step, and read whether the attack was blocked. None: it could not
    be played out (an engine error, too many questions on the way)."""
    from goa2.domain.input import InputResponse
    from goa2.engine.probe import clone_state
    from goa2.engine.session import GameSession

    inner = HeuristicAgent(seed=0, try_options=False)
    try:
        trial = clone_state(state)
        session = GameSession(trial, create_rollback_snapshots=False)
        result = session.advance(
            InputResponse(request_id=request.id, selection=selection_value(option)),
            stop_before_step=_at_combat,
        )
        for _ in range(_PLAY_OUT_STEPS):
            if trial.execution_stack and _at_combat(trial, trial.execution_stack[-1]):
                break
            pending = result.input_request
            if pending is None or pending.request_type.value in (
                "DEFENSE_CARD",
                "SELECT_CARD_OR_PASS",
            ):
                return None
            owner = str(pending.player_id)
            answer = inner.choose_input(
                trial, pending, owned_hero_ids=frozenset({owner}), decision_owner_hero_id=owner
            )
            result = session.advance(
                InputResponse(request_id=pending.id, selection=answer),
                stop_before_step=_at_combat,
            )
        else:
            return None
        step = trial.execution_stack.pop()
        step.resolve(trial, trial.execution_context)
        return bool(trial.execution_context.get("block_succeeded"))
    except Exception:  # ponytail: an engine error falls back to the printed number
        return None


def _hex_mover(state: GameState, request_type: str) -> str | None:
    """The unit a pending hex choice moves or places: the move/place step below
    the choice on the engine's stack that reads its answer (a basic move or
    fast travel: the acting piece). None when the choice moves nobody."""
    if request_type in ("MOVEMENT_HEX", "FAST_TRAVEL_DESTINATION"):
        actor = state.current_actor_id
        return state.resolve_board_actor(str(actor)) if actor else None
    stack = state.execution_stack
    if not stack:
        return None
    top = stack[-1]
    if type(top).__name__ == "SpawnHeroPieceStep":
        return str(top.hero_id)
    key = getattr(top, "output_key", None)
    if not key:
        return None
    for step in reversed(stack[:-1]):
        if getattr(step, "destination_key", None) != key:
            continue
        if not (hasattr(step, "unit_id") or hasattr(step, "unit_key")):
            return None  # it moves or places a token (Min's mines), not a unit
        unit = getattr(step, "unit_id", None)
        if not unit and getattr(step, "unit_key", None):
            unit = state.execution_context.get(step.unit_key)
        if not unit:
            unit = state.current_actor_id
        return str(unit) if unit else None
    return None


def _threats(state: GameState, hero: Hero) -> list[tuple[list[Any], int]]:
    """Enemy heroes who still act this turn with an attack revealed that the
    hero's hand cannot block: (where they stand, how far the attack reaches).
    Public information only: the turn's cards are face up once revealed."""
    if not state.unresolved_hero_ids or hero.team is None:
        return []
    guard = max(
        (
            stats.get_computed_stat(
                state,
                UnitID(str(hero.id)),
                StatType.DEFENSE,
                card.get_base_stat_value(StatType.DEFENSE),
                performing_card=card,
            )
            for card in hero.hand
            if card.current_primary_action in (ActionType.DEFENSE, ActionType.DEFENSE_SKILL)
            or ActionType.DEFENSE in card.current_secondary_actions
        ),
        default=0,
    )
    out: list[tuple[list[Any], int]] = []
    for hid in state.unresolved_hero_ids:
        enemy = state.get_hero(HeroID(str(hid)))
        if enemy is None or enemy.team in (None, hero.team):
            continue
        card = enemy.current_turn_card
        if card is None or card.is_facedown or card.current_primary_action != ActionType.ATTACK:
            continue
        try:
            attack = compute_card_stats(state, UnitID(str(enemy.id)), card)
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        if attack.primary_value > guard:
            out.append((state.get_positions(str(enemy.id)), attack.range))
    return out


def _upgrade_trial(
    agent: HeuristicAgent, state: GameState, request: Any, hero: Hero, card_id: str
) -> float:
    """Take ``card_id`` on a copy and play on through the next round, every hero
    by the rule of thumb with the same seeds for every option: lives the hero's
    team came out ahead (lost by the enemy minus lost by it)."""
    from automata.harness.game_runner import continue_game
    from goa2.domain.input import InputResponse
    from goa2.engine.probe import clone_state
    from goa2.engine.session import GameSession

    team = hero.team
    assert team is not None
    enemy = TeamColor.BLUE if team == TeamColor.RED else TeamColor.RED
    heroes = [str(h.id) for t in state.teams.values() for h in t.heroes]
    inner = {
        hid: HeuristicAgent(seed=i, live_hints=agent._live_hints, try_options=False)
        for i, hid in enumerate(heroes)
    }
    try:
        trial = clone_state(state)
        GameSession(trial, create_rollback_snapshots=False).advance(
            InputResponse(
                request_id=request.id, selection={"hero_id": str(hero.id), "card_id": card_id}
            )
        )
        continue_game(trial, inner, max_rounds=2)  # this round's end, then the next round
    except Exception:  # ponytail: an engine error leaves the option unscored, never a crash
        return 0.0
    return float(
        (trial.teams[team].life_counters - state.teams[team].life_counters)
        - (trial.teams[enemy].life_counters - state.teams[enemy].life_counters)
    )


# A tried option's own action rarely asks more than a few questions.
_PLAY_OUT_STEPS = 30
# Steps read past a pick: the rest of a card is a handful (then the turn's own).
_PICK_LOOKAHEAD = 15
_CARD_COLORS = frozenset({"BLUE", "GOLD", "GREEN", "RED", "SILVER"})


def _names_a_color(request: InputRequest) -> bool:
    """ "Name a card color" (NebKher's Imbue Doubt line)."""
    return request.request_type.value == "SELECT_OPTION" and (
        {str(o.id) for o in request.options} == _CARD_COLORS
    )


def _color_score(state: GameState, team: TeamColor, color: str) -> float:
    """Enemy heroes who may still hold a card of ``color``: none of theirs
    shows it face up among this turn's and this round's played cards or in the
    discard pile, which every player sees."""
    score = 0.0
    for side, roster in state.teams.items():
        if side == team:
            continue
        for enemy in roster.heroes:
            shown = [enemy.current_turn_card, *enemy.played_cards, *enemy.discard_pile]
            gone = {
                c.color.value
                for c in shown
                if c is not None and not c.is_facedown and c.color is not None
            }
            score += color not in gone
    return score


# A zone closer to the fight (10 position points) is worth half a life, about
# a plain minion with its coins: a mode that defeats something now still
# edges one that only relocates (Gydion's Magic Missile over Expeditious Retreat).
_TRIAL_ZONE_SCALE = 20.0


def _token_team(state: GameState, token_id: str) -> TeamColor | None:
    """The team of the hero who placed ``token_id``, if any."""
    for pool in state.token_pool.values():
        for token in pool:
            if str(token.id) == token_id:
                owner = state.get_hero(HeroID(str(token.owner_id))) if token.owner_id else None
                return owner.team if owner else None
    return None


def _clear_score(state: GameState, token_id: str, team: TeamColor) -> float:
    """Clearing an enemy's token helps; an ally's (Widget's Pyro) hurts."""
    owner = _token_team(state, token_id)
    if owner is None:
        return 0.0
    return -5.0 if owner == team else 5.0


def _enemy_token_in_reach(state: GameState, hero_id: str, team: TeamColor) -> bool:
    """An enemy's token the clear action can take: adjacent to the hero."""
    topology = get_topology_service()
    positions = state.get_positions(hero_id)
    for pool in state.token_pool.values():
        for token in pool:
            where = state.entity_locations.get(token.id)
            if where is None or _token_team(state, str(token.id)) in (None, team):
                continue
            if any(topology.distance(p, where, state) <= 1 for p in positions):
                return True
    return False


def _in_discard(state: GameState, player_id: str, card_id: str) -> bool:
    hero = state.get_hero(HeroID(player_id))
    return hero is not None and any(str(c.id) == card_id for c in hero.discard_pile)


def _pieces_wanted(state: GameState, card: Card, positions: list[Any]) -> bool:
    """None of the card's pieces is in a battle zone and the card can place
    one there (ponytail: base radius, item bonuses ignored)."""
    from goa2.domain.models.enums import TokenType

    piece, reach = _PIECE_CARDS[card.id]
    if piece == "turret":
        placed = [state.entity_locations.get(_TURRET_ID)]
    else:
        placed = [
            state.entity_locations.get(t.id) for t in state.token_pool.get(TokenType(piece), [])
        ]
    fights = [z for zid in set(state.battle_zones.values()) if (z := state.board.zones.get(zid))]
    if any(where is not None and where in zone.hexes for where in placed for zone in fights):
        return False
    topology = get_topology_service()
    radius = card.radius_value or 0
    for zone in fights:
        if reach == "radius":
            spots = [(h, radius) for h in zone.hexes]
        else:
            spots = [(h, 1) for h in zone.hexes]
            if reach == "adjacent_or_spawn":
                spots += [(sp.location, radius) for sp in zone.spawn_points]
        if any(topology.distance(p, h, state) <= r for h, r in spots for p in positions):
            return True
    return False


def _idle_in_base(state: GameState, hero: Hero, positions: list[Any]) -> bool:
    """In its own base (the zone where its team respawns) with no fight in a
    zone beside it."""
    from goa2.domain.models.spawn import SpawnType

    for zone_id, zone in state.board.zones.items():
        if any(sp.type == SpawnType.HERO and sp.team == hero.team for sp in zone.spawn_points):
            if not any(p in zone.hexes for p in positions):
                return False
            fights = set(state.battle_zones.values())
            return not fights & {zone_id, *zone.neighbors}
    return False


def _battle_zone_distances(state: GameState) -> dict[str, int]:
    """Zones away from the nearest battle zone, walking zone neighbours."""
    battle = frozenset(state.battle_zone_ids())
    # Map geometry is static, so a named map caches per set of battle zones.
    key = (state.board.map_id, battle)
    if state.board.map_id and key in _BATTLE_DISTANCE_CACHE:
        return _BATTLE_DISTANCE_CACHE[key]
    distances = {zone_id: 0 for zone_id in battle if zone_id in state.board.zones}
    frontier = list(distances)
    while frontier:
        following = []
        for zone_id in frontier:
            for neighbor in state.board.zones[zone_id].neighbors:
                if neighbor in state.board.zones and neighbor not in distances:
                    distances[neighbor] = distances[zone_id] + 1
                    following.append(neighbor)
        frontier = following
    if state.board.map_id:
        _BATTLE_DISTANCE_CACHE[key] = distances
    return distances


def _as_int(v: Any) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _strict_nonnegative_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None
