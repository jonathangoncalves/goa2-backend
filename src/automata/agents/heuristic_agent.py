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
from dataclasses import dataclass, field
from typing import Any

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
from goa2.domain.types import HeroID, UnitID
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
    ) -> None:
        """``exact_cards``: ask the engine's own card menu, on a copy of the
        game, which actions each card offers here (every card text, ~15 ms a
        card), instead of the quick static checks. For real decisions and the
        search root; simulations keep the quick checks."""
        import random

        self._rng = random.Random(seed)
        self._live_hints = live_hints
        self._exact_cards = exact_cards
        # Off only to measure what reading card texts is worth (arena "cards"):
        # attack targeting rules, Reload!'s copy, skills' first choice.
        self._card_rules = card_rules

    # --- helpers -----------------------------------------------------------
    def _enemy_positions(self, state: GameState, team: TeamColor) -> list[Any]:
        """Where the enemies worth closing in on are. An immune unit (a heavy
        minion with friendly support, Death Seeker) is not, since bots kept
        parking next to an immune heavy (live game 02/12), unless it is a heavy
        one kill away from losing its immunity: with a single supporting minion
        left, an ally may clear it this turn and open the heavy up."""
        enemy = TeamColor.BLUE if team == TeamColor.RED else TeamColor.RED
        actor = next((str(h.id) for h in state.teams[team].heroes), None)
        out = []
        for unit in [*state.teams[enemy].heroes, *state.teams[enemy].minions]:
            if (
                actor is not None
                and is_immune_to_actor(unit, state, actor)
                and not (
                    isinstance(unit, Minion) and unit.is_heavy and _supporters(state, unit) <= 1
                )
            ):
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
        best = max(
            hero.hand,
            key=lambda card: (self.score_card(state, hero, card), self._rng.random()),
        )
        return PlanningDecision.commit(best)

    def score_card(self, state: GameState, hero: Hero, card: Card) -> float:
        """Static desirability of committing ``card`` for ``hero`` (higher = better).

        Public so the search layer can reuse it as an expansion prior. Pure and
        side-effect free; does not consult the RNG (callers break ties).
        """
        scored_actions = self.card_actions(state, hero, card)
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
        self, state: GameState, hero: Hero, card: Card
    ) -> list[tuple[float, bool, ActionType]]:
        """``(score, is_primary, action)`` for each action this card can take
        here, as the score sees it (what ``score_card`` ranks)."""
        team = hero.team or TeamColor.RED
        positions = state.get_positions(str(hero.id))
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
            if action == ActionType.SKILL and is_primary:
                # Reload!: the skill performs another card's primary; an attack
                # with a target there scores as that attack.
                copied = _copied_primary_card(state, hero, card) if self._card_rules else None
                if copied is not None and copied.current_primary_action == ActionType.ATTACK:
                    copied_stats = compute_card_stats(state, UnitID(hero_id), copied)
                    if self._legal_attack_targets(
                        state, hero, copied, copied_stats.range, text=True
                    ):
                        action, value = ActionType.ATTACK, copied_stats.primary_value
                        attack_card, attack_range = copied, copied_stats.range
            legal_attack_targets: list[tuple[str, str]] = []
            if action == ActionType.ATTACK:
                if not can_perform_action_on_card(state, hero_id, action, attack_card):
                    continue
                legal_attack_targets = self._legal_attack_targets(
                    state, hero, attack_card, attack_range, text=is_primary
                )
                # The engine's menu may know a target the quick check cannot see
                # (a charge moves first: Mad Dash, Combat Reflexes).
                if not legal_attack_targets and offered is None:
                    continue
            elif offered is None and not self._is_card_action_available(
                state, hero, card, action, card_stats.range
            ):
                continue
            if (
                offered is None
                and is_primary
                and action == ActionType.SKILL
                and self._card_rules
                and _first_choice_open(state, hero, card) is False
            ):
                continue  # its first choice has nothing to pick: the menu would not offer it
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
        if not self._enemy_hero_in_reach(state, hero, positions):
            if ActionType.MOVEMENT in actions:
                hint += _LIVE_ADVANCE_BONUS
            if card.primary_action == ActionType.ATTACK and ActionType.ATTACK not in actions:
                hint -= _LIVE_KEEP_ATTACK_PENALTY
        return hint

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
            return self._choose_upgrade(request)

        if not opts:
            return "SKIP" if request.can_skip else None

        if rt in ("SELECT_UNIT", "SELECT_ENEMY", "SELECT_UNIT_OR_TOKEN", "SELECT_NUMBER"):
            # Equal targets (a hero and a minion score the same) and "choose one"
            # modes break at random, not by list order.
            best = max(
                opts, key=lambda o: (self.score_option(state, request, o), self._rng.random())
            )
        else:
            best = max(opts, key=lambda o: self.score_option(state, request, o))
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
            return self._unit_score(state, option, self._acting_team(state, request))

        if rt in ("SELECT_HEX", "MOVEMENT_HEX", "FAST_TRAVEL_DESTINATION", "CHOOSE_RESPAWN_HEX"):
            return self._hex_score(state, option, self._acting_team(state, request))

        if rt == "SELECT_NUMBER":
            if "raw" in option.metadata:
                # A labelled "choose one" mode: the number is just its position, not
                # an amount, so no mode is preferred (ties break at random).
                return 0.0
            # An amount (push/move/repeat): more is usually better.
            return float(_as_int(selection_value(option)))

        if rt in ("DEFENSE_CARD", "SELECT_CARD_OR_PASS"):
            return self._defense_score(request, option)

        if rt == "CHOOSE_RESPAWN":
            # Back on the board beats waiting a turn off it.
            return 1.0 if option.id == "RESPAWN" else 0.0

        # Default: no preference between concrete options.
        return 0.0

    # --- scoring -----------------------------------------------------------
    def _defense_score(self, request: InputRequest, option: Any) -> float:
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
        if not isinstance(needed, int):
            return float(value)
        if value < needed:
            return -1.0
        return 10.0 - 0.5 * (value - needed)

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
        if action not in (ActionType.MOVEMENT, ActionType.FAST_TRAVEL, ActionType.ATTACK):
            return fallback

        try:
            actor_id = str(state.current_actor_id or request.player_id)
            board_actor_id = state.resolve_board_actor(actor_id)
            current = state.get_position(board_actor_id)
            actor = state.get_unit(UnitID(board_actor_id))
            hero = state.get_hero(HeroID(actor_id))
        except (AttributeError, KeyError, TypeError, ValueError):
            return fallback
        if (
            current is None
            or actor is None
            or hero is None
            or hero.is_multi_piece
            or hero.current_turn_card is None
        ):
            return fallback

        if action == ActionType.ATTACK:
            return self._basic_attack_score(state, option, actor_id, board_actor_id, fallback)

        team = actor.team
        if team is None:
            return fallback
        current_score = self._position_score(state, current, team)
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

        enemies = self._enemy_positions(state, team)
        scores = [
            self._position_score(state, destination, team, enemies) for destination in destinations
        ]
        legal_scores = [score for score in scores if score is not None]
        if not legal_scores:
            return fallback
        gain = max(legal_scores) - current_score
        positional_score = _POSITIONAL_ACTION_BASELINE + gain / _POSITIONAL_GAIN_SCALE
        if (
            self._live_hints
            and gain > 0
            and not self._enemy_hero_in_reach(state, hero, state.get_positions(str(hero.id)))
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
            # Nothing to hit: the attack would end the turn like a hold. This
            # holds for attacks with card text too (planning already skips them).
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

    def _hex_score(self, state: GameState, option: Any, team: TeamColor) -> float:
        hexd = option.metadata.get("hex")
        if hexd is None:
            return 0.0
        try:
            destination = Hex.model_validate(hexd)
        except (TypeError, ValueError):
            return 0.0
        return self._position_score(state, destination, team) or 0.0

    def _position_score(
        self,
        state: GameState,
        destination: Hex,
        team: TeamColor,
        enemies: list[Any] | None = None,
    ) -> float | None:
        """``enemies``: ``_enemy_positions(state, team)``, when scoring many
        destinations of one state."""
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
        return 10.0 * float(len(state.board.zones) - from_fight) + approach

    def _choose_upgrade(self, request: InputRequest) -> Any:
        players = request.context.get("players", {})
        for hid, info in players.items():
            if info.get("remaining", 0) > 0 and info.get("options"):
                # Prefer a group containing an attack card; else first group.
                groups = info["options"]
                group = next(
                    (
                        g
                        for g in groups
                        if any(
                            d.get("primary_action") == ActionType.ATTACK
                            for d in g.get("card_details", [])
                        )
                    ),
                    groups[0],
                )
                pair = group.get("pair") or [d["id"] for d in group.get("card_details", [])]
                return {"hero_id": hid, "card_id": pair[0]}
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
_FIRST_CHOICE_EFFECTS: dict[str, bool] = {}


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


def _first_choice_open(state: GameState, hero: Hero, card: Card) -> bool | None:
    """Whether the card's first choice has anything to pick, asked of that
    choice itself on the live position (the check the engine's menu dry run
    stops at, without copying the game). None when the text does not start
    with a plain mandatory choice (choose-one modes, counts, conditions)."""
    key = card.current_effect_id
    if key is None or _FIRST_CHOICE_EFFECTS.get(key) is False:
        return None
    steps = _card_steps(state, hero, card)
    from goa2.domain.models.enums import TargetType
    from goa2.engine.steps import MultiSelectStep, SelectStep

    first = steps[0] if steps else None
    plain = (
        isinstance(first, SelectStep | MultiSelectStep)
        and first.is_mandatory
        and first.active_if_key is None
        and first.target_type != TargetType.NUMBER
    )
    _FIRST_CHOICE_EFFECTS[key] = plain
    if not plain:
        return None
    assert first is not None
    saved = state.current_actor_id
    state.current_actor_id = hero.id
    try:
        result = first.model_copy(deep=True).resolve(state, {})
    except Exception:  # ponytail: an engine error keeps the quick checks, never a crash
        return None
    finally:
        state.current_actor_id = saved
    if result.abort_action:
        return False
    if result.requires_input:
        return bool(result.input_request is not None and result.input_request.options)
    return True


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


def _supporters(state: GameState, heavy: Minion) -> int:
    """Other minions of the heavy's team in its lane's battle zone: what keeps
    it immune (goa2.engine.rules.is_immune_to_actor)."""
    zone_id = state.battle_zone_for_lane(heavy.lane_id)
    zone = state.board.zones.get(zone_id) if zone_id else None
    team = state.teams.get(heavy.team) if heavy.team is not None else None
    if zone is None or team is None:
        return 0
    return sum(
        1
        for m in team.minions
        if m.id != heavy.id
        and m.lane_id == heavy.lane_id
        and state.entity_locations.get(m.id) in zone.hexes
    )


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
