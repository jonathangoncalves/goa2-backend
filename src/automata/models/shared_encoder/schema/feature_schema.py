"""Torch-free, artifact-pinnable feature declarations and vectorization."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from functools import cached_property, lru_cache
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from automata.decision import DecisionSemanticRole
from automata.models.contracts import (
    CandidateID,
    DecisionObservation,
    EncodedCandidate,
    LearnedObservation,
    StableValueObservation,
    Viewer,
)
from automata.models.shared_encoder.schema import vocabulary_v3 as V3
from goa2.domain.input import InputRequestType

# v3 (04/12/2026): v2 declared card, effect, marker, token and entity categories
# with empty vocabularies and only 4 hero names, so the network saw nearly all
# of them as UNK (docs/ia, "O que a rede enxerga").
# v4 (04/12/2026): the numbers sent with a request (a defense's attack value
# and defense needed) and with each option (an action's value, a card's
# defense) reach the network; the heuristic decides with them.
# v5 (05/12/2026), stable value v3: Snorri's runes, which one sits below each
# turn slot and which one is active now; v4 only counted them, so neither the
# network nor the search could learn how to lay them or play around them.
# Also the initiative coin from the viewer's side (OWN/ENEMY): the network
# only had its color (RED/BLUE), and it is never told its own color.
TensorSchemaID = Literal["goa2-tensor-features-v5"]
TensorSchemaVersion = Literal[5]
TENSOR_SCHEMA_ID: TensorSchemaID = "goa2-tensor-features-v5"
TENSOR_SCHEMA_VERSION: TensorSchemaVersion = 5

StableValueTensorSchemaID = Literal["goa2-stable-value-tensor-v3"]
StableValueTensorSchemaVersion = Literal[3]
STABLE_VALUE_TENSOR_SCHEMA_ID: StableValueTensorSchemaID = "goa2-stable-value-tensor-v3"
STABLE_VALUE_TENSOR_SCHEMA_VERSION: StableValueTensorSchemaVersion = 3
STABLE_VALUE_TENSOR_SCHEMA_DIGEST = (
    "842328b1cd43866ff7db2bd0ddbb3fd3d8ea9f94923b08204f89dd73b59d466c"
)

_RESERVED = ("PAD", "UNK", "MISSING")
_RUNES = ("AXE", "BIRD", "ANVIL", "HORN")  # goa2 RuneType, upper-cased
_MAX_HASHED_FEATURE_DIMENSION = 4096
_MAX_HASHED_FEATURE_NGRAM = 16

# These are literal, immutable schema-v2 snapshots. Never derive a released
# vocabulary from the live enums: adding an enum member must not silently alter
# a tensor-schema digest. Extend these only as part of an explicit schema bump.
DECISION_CONTEXT_REQUEST_TYPES_V2: tuple[str, ...] = (
    "NONE",
    "ACTION_CHOICE",
    "MOVEMENT_HEX",
    "DEFENSE_CARD",
    "TIE_BREAKER",
    "SELECT_ALLY",
    "FAST_TRAVEL_DESTINATION",
    "SELECT_ENEMY",
    "UPGRADE_CHOICE",
    "SELECT_UNIT",
    "SELECT_UNIT_OR_TOKEN",
    "SELECT_HEX",
    "SELECT_CARD",
    "SELECT_NUMBER",
    "CHOOSE_ACTION",
    "SELECT_CARD_OR_PASS",
    "SELECT_OPTION",
    "CHOOSE_ACTOR",
    "CHOOSE_RESPAWN",
    "CHOOSE_RESPAWN_HEX",
    "UPGRADE_PHASE",
    "CONFIRM_PASSIVE",
)
DECISION_CONTEXT_SEMANTIC_ROLES_V2: tuple[str, ...] = (
    "PLANNING",
    "ACTION_CHOICE",
    "MOVEMENT_DESTINATION",
    "ATTACK_TARGET",
    "DEFENSE_REACTION",
    "PASSIVE_REACTION",
    "RESPAWN_CHOICE",
    "RESPAWN_DESTINATION",
    "ACTOR_CHOICE",
    "UPGRADE_CHOICE",
    "CARD_SELECTION",
    "UNIT_SELECTION",
    "SPATIAL_SELECTION",
    "NUMBER_SELECTION",
    "OPTION_SELECTION",
)

_missing_request_types = {item.value for item in InputRequestType}.difference(
    DECISION_CONTEXT_REQUEST_TYPES_V2
)
_missing_semantic_roles = {item.value for item in DecisionSemanticRole}.difference(
    DECISION_CONTEXT_SEMANTIC_ROLES_V2
)
if _missing_request_types or _missing_semantic_roles:
    raise RuntimeError(
        "current decision enums are not covered by the frozen tensor-schema-v2 "
        f"vocabularies: request_types={sorted(_missing_request_types)!r}, "
        f"semantic_roles={sorted(_missing_semantic_roles)!r}; bump the tensor schema"
    )


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class NumericFeature(_Frozen):
    source: str = Field(min_length=1)
    dtype: Literal["BOOLEAN", "INTEGER", "FLOAT"]
    default: bool | int | float
    normalization: Literal["NONE", "STANDARD", "MIN_MAX", "SIGNED_LOG"] = "NONE"
    policy: Literal["DIRECT", "COUNT", "SUM", "MEAN", "MAX"] = "DIRECT"


class HashedStringFeature(_Frozen):
    """Executable declaration for a fixed-width open-world string feature."""

    source: str = Field(min_length=1)
    namespace: Literal["ACTION", "OPTION"]
    algorithm: Literal["BLAKE2B_SIGNED_CHARACTER_NGRAM"] = "BLAKE2B_SIGNED_CHARACTER_NGRAM"
    algorithm_version: Literal[1] = 1
    dimension: int = Field(gt=0, le=_MAX_HASHED_FEATURE_DIMENSION)
    min_n: int = Field(gt=0)
    max_n: int = Field(gt=0, le=_MAX_HASHED_FEATURE_NGRAM)
    character_unit: Literal["UNICODE_CODE_POINT"] = "UNICODE_CODE_POINT"
    boundary_markers: Literal[True] = True
    framing: Literal["CANONICAL_JSON_UTF8"] = "CANONICAL_JSON_UTF8"
    digest_size: Literal[16] = 16
    index_bytes: Literal["DIGEST_0_TO_7_BIG_ENDIAN"] = "DIGEST_0_TO_7_BIG_ENDIAN"
    sign_bit: Literal["DIGEST_BYTE_8_LOW_BIT"] = "DIGEST_BYTE_8_LOW_BIT"
    normalization: Literal["L2"] = "L2"

    @model_validator(mode="after")
    def _valid_ngram_range(self) -> HashedStringFeature:
        if self.min_n > self.max_n:
            raise ValueError("hashed string min_n cannot exceed max_n")
        return self


class CategoricalFeature(_Frozen):
    source: str = Field(min_length=1)
    vocabulary: tuple[str, ...]
    policy: Literal["DIRECT"] = "DIRECT"

    @cached_property
    def index_of(self) -> dict[str, int]:
        # Card effect ids made the vocabularies long (v3); a tuple scan per value
        # would grow with them.
        return {value: index for index, value in enumerate(self.vocabulary)}

    @model_validator(mode="after")
    def _valid_vocabulary(self) -> CategoricalFeature:
        if self.vocabulary[:3] != _RESERVED or len(set(self.vocabulary)) != len(self.vocabulary):
            raise ValueError("categorical vocabulary must have unique PAD/UNK/MISSING prefixes")
        return self


class ReferenceFeature(_Frozen):
    source: str = Field(min_length=1)
    required: bool
    policy: Literal["DIRECT"] = "DIRECT"


class IgnoredFeature(_Frozen):
    source: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    policy: Literal["IGNORE"] = "IGNORE"


class RecordFeatureSchema(_Frozen):
    kind: str = Field(min_length=1)
    numeric: tuple[NumericFeature, ...] = ()
    hashed: tuple[HashedStringFeature, ...] = ()
    categorical: tuple[CategoricalFeature, ...] = ()
    references: tuple[ReferenceFeature, ...] = ()
    ignored: tuple[IgnoredFeature, ...] = ()

    @model_validator(mode="after")
    def _unique_sources(self) -> RecordFeatureSchema:
        sources = [item.source for item in self.numeric]
        sources.extend(item.source for item in self.hashed)
        sources.extend(item.source for item in self.categorical)
        sources.extend(item.source for item in self.references)
        sources.extend(item.source for item in self.ignored)
        if len(sources) != len(set(sources)):
            raise ValueError(f"duplicate feature declaration in {self.kind}")
        return self

    @cached_property
    def numeric_plan(self) -> tuple[tuple[str, int, float, NumericFeature], ...]:
        """(source, fast case, missing value, feature) per numeric column: the
        vectorizer inlines the common cases (06/12, ~12% of a search leaf went
        to one call per value); code 3 always takes the full path."""
        codes = {"BOOLEAN": 0, "INTEGER": 1, "FLOAT": 2}
        return tuple(
            (
                item.source,
                codes[item.dtype] if item.policy == "DIRECT" else 3,
                float(item.default),
                item,
            )
            for item in self.numeric
        )

    @cached_property
    def declared_sources(self) -> frozenset[str]:
        """Every source field this record declares (vectorize checks per record)."""
        return frozenset(
            item.source
            for group in (
                self.numeric,
                self.hashed,
                self.categorical,
                self.references,
                self.ignored,
            )
            for item in group
        )


class VectorizedToken(_Frozen):
    local_ref: str
    kind: str
    numeric: tuple[float, ...]
    numeric_valid: tuple[bool, ...]
    categorical: tuple[int, ...]
    references: tuple[int, ...]
    reference_valid: tuple[bool, ...]


class VectorizedRelationship(_Frozen):
    source_ref: str
    target_ref: str
    source_index: int
    target_index: int
    kind: str
    numeric: tuple[float, ...]
    numeric_valid: tuple[bool, ...]
    categorical: tuple[int, ...]


class VectorizedCandidate(_Frozen):
    kind: str
    numeric: tuple[float, ...]
    numeric_valid: tuple[bool, ...]
    categorical: tuple[int, ...]
    references: tuple[int, ...]
    reference_valid: tuple[bool, ...]


class VectorizedDecisionContext(_Frozen):
    numeric: tuple[float, ...]
    numeric_valid: tuple[bool, ...]
    categorical: tuple[int, ...]


class VectorizedDecision(_Frozen):
    decision_context: VectorizedDecisionContext | None = None
    tokens: tuple[VectorizedToken, ...]
    relationships: tuple[VectorizedRelationship, ...]
    candidates: tuple[VectorizedCandidate, ...]
    candidate_ids: tuple[CandidateID, ...]


class VectorizedValueContext(_Frozen):
    """One candidate-free stable-boundary context row."""

    numeric: tuple[float, ...]
    numeric_valid: tuple[bool, ...]
    categorical: tuple[int, ...]


class VectorizedStableValue(_Frozen):
    """A graph vectorized under one explicitly pinned stable-value schema."""

    tensor_schema_id: StableValueTensorSchemaID
    tensor_schema_version: StableValueTensorSchemaVersion
    tensor_schema_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    viewer: Viewer
    value_context: VectorizedValueContext
    tokens: tuple[VectorizedToken, ...]
    relationships: tuple[VectorizedRelationship, ...]


def _n(
    source: str,
    dtype: Literal["BOOLEAN", "INTEGER", "FLOAT"] = "INTEGER",
    *,
    default: bool | int | float = 0,
    normalization: Literal["NONE", "STANDARD", "MIN_MAX", "SIGNED_LOG"] = "NONE",
    policy: Literal["DIRECT", "COUNT", "SUM", "MEAN", "MAX"] = "DIRECT",
) -> NumericFeature:
    return NumericFeature(
        source=source,
        dtype=dtype,
        default=default,
        normalization=normalization,
        policy=policy,
    )


def _b(source: str) -> NumericFeature:
    return _n(source, "BOOLEAN", default=False)


def _h(source: str, namespace: Literal["ACTION", "OPTION"]) -> HashedStringFeature:
    return HashedStringFeature(
        source=source,
        namespace=namespace,
        dimension=64,
        min_n=1,
        max_n=4,
    )


def _c(source: str, *values: str) -> CategoricalFeature:
    return CategoricalFeature(source=source, vocabulary=(*_RESERVED, *values))


def _r(source: str, required: bool = True) -> ReferenceFeature:
    return ReferenceFeature(source=source, required=required)


def _i(source: str, reason: str) -> IgnoredFeature:
    return IgnoredFeature(source=source, reason=reason)


def _record(
    kind: str,
    *,
    numeric: tuple[NumericFeature, ...] = (),
    hashed: tuple[HashedStringFeature, ...] = (),
    categorical: tuple[CategoricalFeature, ...] = (),
    references: tuple[ReferenceFeature, ...] = (),
    ignored: tuple[IgnoredFeature, ...] = (),
) -> RecordFeatureSchema:
    return RecordFeatureSchema(
        kind=kind,
        numeric=numeric,
        hashed=hashed,
        categorical=categorical,
        references=references,
        ignored=ignored,
    )


def _token_schemas() -> tuple[RecordFeatureSchema, ...]:
    raw_id = "Observation-local/public ID is retained only for reference alignment."
    return (
        _record(
            "GLOBAL",
            numeric=tuple(
                _n(name)
                for name in (
                    "round",
                    "turn",
                    "team_count",
                    "hero_count",
                    "lane_count",
                    "playable_tile_count",
                )
            ),
            categorical=(
                _c("map_id", *V3.MAP_IDS_V3),
                _c("game_type", *V3.GAME_TYPES_V3),
                _c("phase", *V3.GAME_PHASES_V3),
                _c("tie_breaker_team", "RED", "BLUE"),
                _c("tie_breaker_relation", "OWN", "ENEMY"),
            ),
        ),
        _record(
            "TEAM",
            numeric=(
                *(
                    _n(name)
                    for name in (
                        "life_counters",
                        "hero_count",
                        "alive_hero_count",
                        "physical_piece_count",
                        "minion_count",
                        "total_level",
                        "total_gold",
                    )
                ),
                _n("mean_level", "FLOAT"),
                _n("mean_gold", "FLOAT"),
            ),
            categorical=(_c("relation", "OWN", "ENEMY", "PUBLIC"),),
            ignored=(_i("team_id", raw_id),),
        ),
        _record(
            "HERO",
            numeric=(
                _n("level"),
                _n("gold"),
                _n("items", policy="COUNT"),
                _n("wish_cast_count"),
                _n("rune_slots", policy="COUNT"),
                _b("is_current_actor"),
                _b("is_decision_owner"),
                _b("is_acting_piece"),
            ),
            categorical=(
                _c("name", *V3.HERO_NAMES_V3),
                _c("relation", "SELF", "ALLY", "ENEMY", "PUBLIC"),
                *(_c(f"rune_turn_{slot}", *_RUNES) for slot in (1, 2, 3, 4)),
                _c("active_rune", *_RUNES),
            ),
            references=(_r("team_ref"),),
            ignored=(
                _i("title", "Duplicated by the hero name."),
                _i("hero_id", raw_id),
                _i("team_id", raw_id),
                _i(
                    "adapter_features",
                    "Hero adapter tensors require their own versioned declaration.",
                ),
            ),
        ),
        _record(
            "TILE",
            numeric=(*(_n(name) for name in ("q", "r", "s")), _b("is_terrain"), _b("has_occupant")),
            categorical=(_c("spawn_team", "RED", "BLUE"), _c("spawn_type", "HERO", "MINION")),
            ignored=(_i("zone_id", raw_id),),
        ),
        _record(
            "ZONE",
            numeric=(_n("neighbor_count"), _n("spawn_point_count"), _b("is_battle_zone")),
            ignored=(_i("zone_id", raw_id),),
        ),
        _record(
            "LANE",
            numeric=(
                _n("zone_count"),
                _n("battle_zone_index"),
                _n("signed_battle_zone_advantage", "FLOAT"),
                _n("wave_counter"),
            ),
            references=(_r("battle_zone_ref", False),),
            ignored=(
                _i("lane_id", raw_id),
                _i("ordered_zone_refs", "Lane membership is represented by ZONE_IN_LANE edges."),
            ),
        ),
        _record(
            "UNIT",
            numeric=(
                _b("is_current_actor"),
                _b("is_decision_owner"),
                _b("is_acting_piece"),
                _b("is_positioned"),
                _n("value"),
                _b("is_heavy"),
            ),
            categorical=(
                _c("unit_type", "HERO", "HERO_PIECE", "MINION"),
                _c("relation", "SELF", "ALLY", "ENEMY", "PUBLIC"),
                _c("minion_type", *V3.MINION_TYPES_V3),
            ),
            references=(
                _r("owner_ref"),
                _r("tile_ref", False),
                _r("zone_ref", False),
                _r("lane_ref", False),
            ),
            ignored=(_i("entity_id", raw_id), _i("team_id", raw_id)),
        ),
        _record(
            "CARD",
            numeric=(
                _n("count"),
                _n("primary_action_value"),
                _n("secondary_attack"),
                _n("secondary_defense"),
                _n("secondary_movement"),
                _n("initiative"),
                _b("is_facedown"),
                _b("is_ranged"),
                _n("range_value"),
                _n("radius_value"),
                _b("is_active"),
                _n("spell_rank"),
            ),
            categorical=(
                _c("area", *V3.CARD_AREAS_V3),
                _c("visibility", *V3.CARD_VISIBILITY_V3),
                _c("tier", *V3.CARD_TIERS_V3),
                _c("color", *V3.CARD_COLORS_V3),
                _c("primary_action", *V3.ACTION_TYPES_V3),
                _c("effect_id", *V3.CARD_EFFECT_IDS_V3),
                _c("state", *V3.CARD_STATES_V3),
                _c("item", *V3.STAT_TYPES_V3),
            ),
            references=(_r("owner_ref"),),
            ignored=(
                _i("name", "Duplicated by the card effect id."),
                _i("image_id", "Duplicated by color and tier."),
                _i(
                    "secondary_actions",
                    "Encoded as secondary_attack/defense/movement; Hold, Fast Travel and "
                    "Clear follow from the card's other actions.",
                ),
                _i("card_id", raw_id),
                _i("effect_text", "Free-form display text is not a stable model identity."),
            ),
        ),
        _record(
            "EFFECT",
            numeric=(
                _b("is_active"),
                _n("stat_value", "FLOAT"),
                _n("split_value", "FLOAT"),
                _n("scope_range"),
            ),
            categorical=(
                _c("effect_type", *V3.EFFECT_TYPES_V3),
                _c("duration", "THIS_TURN", "NEXT_TURN", "THIS_ROUND", "PASSIVE"),
                _c("stat_type", *V3.STAT_TYPES_V3),
                _c("split_axis", *V3.SPLIT_AXES_V3),
                _c("named_color", *V3.CARD_COLORS_V3),
                _c("scope_shape", *V3.EFFECT_SHAPES_V3),
                _c("scope_affects", *V3.EFFECT_AFFECTS_V3),
            ),
            ignored=(
                _i("effect_id", raw_id),
                _i(
                    "scope",
                    "Encoded as scope_shape/scope_affects/scope_range; the origin is not "
                    "linked to a tile or unit yet.",
                ),
            ),
        ),
        _record(
            "MARKER",
            numeric=(_n("value", "FLOAT"),),
            categorical=(_c("marker_type", *V3.MARKER_TYPES_V3),),
            references=(_r("target_ref", False), _r("source_ref", False)),
        ),
        _record(
            "TOKEN",
            numeric=(_b("is_facedown"), _b("is_passable")),
            categorical=(_c("token_type", *V3.TOKEN_TYPES_V3),),
            references=(_r("owner_ref", False), _r("tile_ref")),
            ignored=(_i("name", "Duplicated by the token type."), _i("entity_id", raw_id)),
        ),
        _record(
            "ENTITY",
            numeric=(_b("is_obstacle"),),
            categorical=(_c("entity_kind", *V3.ENTITY_KINDS_V3),),
            references=(_r("owner_ref", False), _r("tile_ref", False)),
            ignored=(_i("name", "Duplicated by the entity kind."), _i("entity_id", raw_id)),
        ),
    )


def _relationship_schemas() -> tuple[RecordFeatureSchema, ...]:
    empty = tuple(
        _record(kind)
        for kind in (
            "HEX_ADJACENT",
            "IN_LANE",
            "IN_ZONE",
            "OWNS",
            "POSITIONED_AT",
            "TILE_IN_ZONE",
            "ZONE_ADJACENT",
            "ZONE_IN_LANE",
        )
    )
    unit = _record(
        "UNIT_TO_UNIT",
        numeric=(
            *(_n(name) for name in ("delta_q", "delta_r", "delta_s", "hex_distance")),
            _n("path_distance", "FLOAT"),
            *(
                _b(name)
                for name in (
                    "path_exists",
                    "is_adjacent",
                    "topology_is_adjacent",
                    "is_straight_line",
                    "has_line_of_sight",
                    "same_zone",
                    "same_lane",
                )
            ),
            _n("lane_progress_delta", "FLOAT"),
            *(
                _b(name)
                for name in (
                    "reachable",
                    "threatens",
                    "supports",
                    "path_distance_valid",
                    "has_line_of_sight_valid",
                    "reachable_valid",
                    "threatens_valid",
                    "supports_valid",
                )
            ),
        ),
        categorical=(_c("relation", "SELF", "ALLY", "ENEMY", "PUBLIC"),),
    )
    return (*empty, unit)


def _candidate_schemas() -> tuple[RecordFeatureSchema, ...]:
    raw = "Exact engine selection identity remains Python-side for output alignment."
    common_ignored = (
        _i("selection", raw),
        _i("features", "No candidate extension fields are declared in schema v1."),
    )
    return (
        _record("FINISH", references=(_r("target_ref", False),), ignored=common_ignored),
        _record("SKIP", references=(_r("target_ref", False),), ignored=common_ignored),
        _record(
            "CARD",
            numeric=(_n("option_defense_value", "FLOAT"), _n("option_base_defense", "FLOAT")),
            references=(_r("target_ref"),),
            ignored=(*common_ignored, _i("card_id", raw)),
        ),
        _record(
            "UNIT", references=(_r("target_ref"),), ignored=(*common_ignored, _i("unit_id", raw))
        ),
        _record(
            "HEX",
            numeric=(_n("q"), _n("r"), _n("s")),
            references=(_r("target_ref"),),
            ignored=common_ignored,
        ),
        _record(
            "NUMBER",
            numeric=(_n("value", "FLOAT"),),
            references=(_r("target_ref", False),),
            ignored=common_ignored,
        ),
        _record(
            "OPTION",
            hashed=(_h("option_id", "OPTION"),),
            references=(_r("target_ref", False),),
            ignored=common_ignored,
        ),
        _record(
            "ACTION",
            numeric=(_n("option_value", "FLOAT"),),
            hashed=(_h("action_id", "ACTION"),),
            references=(_r("target_ref", False),),
            ignored=common_ignored,
        ),
        _record(
            "ENTITY",
            references=(_r("target_ref"),),
            ignored=(
                *common_ignored,
                _i("entity_ref", "Duplicated by the typed target_ref reference."),
            ),
        ),
    )


def _decision_context_schema() -> RecordFeatureSchema:
    return _record(
        "DECISION_CONTEXT",
        numeric=(
            _b("can_skip"),
            *(_n(name, "FLOAT") for name in ("attack_value", "defense_needed", "minion_modifier")),
        ),
        categorical=(
            _c("decision_kind", "CARD", "INPUT"),
            _c("input_request_type", *DECISION_CONTEXT_REQUEST_TYPES_V2),
            _c("semantic_role", *DECISION_CONTEXT_SEMANTIC_ROLES_V2),
        ),
    )


def _value_context_schema() -> RecordFeatureSchema:
    return _record(
        "STABLE_VALUE_CONTEXT",
        categorical=(_c("boundary_kind", "ACTOR_READY", "PLANNING_READY"),),
    )


def _schema_digest(
    *,
    schema_version: int,
    schema_id: str,
    observation_schema_version: int,
    tokens: tuple[RecordFeatureSchema, ...],
    relationships: tuple[RecordFeatureSchema, ...],
    candidates: tuple[RecordFeatureSchema, ...],
    decision_context: RecordFeatureSchema | None = None,
) -> str:
    payload = {
        "schema_version": schema_version,
        "schema_id": schema_id,
        "observation_schema_version": observation_schema_version,
        "tokens": [item.model_dump(mode="json") for item in tokens],
        "relationships": [item.model_dump(mode="json") for item in relationships],
        "candidates": [item.model_dump(mode="json") for item in candidates],
    }
    if decision_context is not None:
        payload["decision_context"] = decision_context.model_dump(mode="json")
    return hashlib.sha256(
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
    ).hexdigest()


def _vectorize_graph(
    observation: LearnedObservation,
    *,
    token_by_kind: dict[str, RecordFeatureSchema],
    relationship_by_kind: dict[str, RecordFeatureSchema],
    training: bool,
) -> tuple[tuple[VectorizedToken, ...], tuple[VectorizedRelationship, ...]]:
    """Vectorize the graph shared by policy decisions and stable values."""
    if observation.schema_version != 2:
        raise ValueError("graph observation schema version is incompatible with tensor schema")
    index_by_ref = {token.local_ref: index for index, token in enumerate(observation.tokens)}
    if len(index_by_ref) != len(observation.tokens):
        raise ValueError("graph observation token refs must be unique")

    tokens: list[VectorizedToken] = []
    for token in observation.tokens:
        record_schema = TensorFeatureSchema._require_kind(token_by_kind, token.kind, "token")
        numeric, valid, categorical = TensorFeatureSchema._values(
            record_schema, token.features, training=training
        )
        references, reference_valid = TensorFeatureSchema._references(
            record_schema, token.features, index_by_ref
        )
        tokens.append(
            VectorizedToken(
                local_ref=token.local_ref,
                kind=token.kind,
                numeric=numeric,
                numeric_valid=valid,
                categorical=categorical,
                references=references,
                reference_valid=reference_valid,
            )
        )

    relationships: list[VectorizedRelationship] = []
    for edge in observation.relationships:
        record_schema = TensorFeatureSchema._require_kind(
            relationship_by_kind, edge.kind, "relationship"
        )
        if edge.source_ref not in index_by_ref or edge.target_ref not in index_by_ref:
            raise ValueError("relationship reference does not identify a token")
        if _featureless(record_schema) and not edge.features:
            # Board edges (~3.500 per observation) carry no features: every
            # field is a ref, an index or empty, so there is nothing to
            # validate (docs/ia, Velocidade).
            relationships.append(
                _bare_relationship(
                    edge.source_ref,
                    edge.target_ref,
                    index_by_ref[edge.source_ref],
                    index_by_ref[edge.target_ref],
                    edge.kind,
                )
            )
            continue
        numeric, valid, categorical = TensorFeatureSchema._values(
            record_schema, edge.features, training=training
        )
        relationships.append(
            VectorizedRelationship(
                source_ref=edge.source_ref,
                target_ref=edge.target_ref,
                source_index=index_by_ref[edge.source_ref],
                target_index=index_by_ref[edge.target_ref],
                kind=edge.kind,
                numeric=numeric,
                numeric_valid=valid,
                categorical=categorical,
            )
        )
    return tuple(tokens), tuple(relationships)


@lru_cache(maxsize=1 << 16)
def _bare_relationship(
    source_ref: str, target_ref: str, source_index: int, target_index: int, kind: str
) -> VectorizedRelationship:
    """A featureless edge's vector, shared: the board's ~3.600 edges repeat in
    every observation of a map, and building them was ~10% of a recorded game
    (06/12). The record is frozen, so sharing it is safe."""
    return VectorizedRelationship.model_construct(
        source_ref=source_ref,
        target_ref=target_ref,
        source_index=source_index,
        target_index=target_index,
        kind=kind,
        numeric=(),
        numeric_valid=(),
        categorical=(),
    )


def _featureless(record_schema: RecordFeatureSchema) -> bool:
    return not (record_schema.numeric or record_schema.hashed or record_schema.categorical)


class TensorFeatureSchema(_Frozen):
    """Immutable declarations that convert observations to primitive arrays."""

    schema_version: TensorSchemaVersion = TENSOR_SCHEMA_VERSION
    schema_id: TensorSchemaID = TENSOR_SCHEMA_ID
    observation_schema_version: Literal[4] = 4
    decision_context: RecordFeatureSchema | None = None
    tokens: tuple[RecordFeatureSchema, ...]
    relationships: tuple[RecordFeatureSchema, ...]
    candidates: tuple[RecordFeatureSchema, ...]
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    _CURRENT: ClassVar[TensorFeatureSchema | None] = None

    @cached_property
    def _token_by_kind(self) -> dict[str, RecordFeatureSchema]:
        return {item.kind: item for item in self.tokens}

    @cached_property
    def _relationship_by_kind(self) -> dict[str, RecordFeatureSchema]:
        return {item.kind: item for item in self.relationships}

    @cached_property
    def _candidate_by_kind(self) -> dict[str, RecordFeatureSchema]:
        return {item.kind: item for item in self.candidates}

    @model_validator(mode="after")
    def _valid_digest_and_kinds(self) -> TensorFeatureSchema:
        for collection in (self.tokens, self.relationships, self.candidates):
            kinds = [item.kind for item in collection]
            if len(kinds) != len(set(kinds)):
                raise ValueError("record schema kinds must be unique")
        identity = (self.schema_id, self.schema_version, self.observation_schema_version)
        if identity != (TENSOR_SCHEMA_ID, TENSOR_SCHEMA_VERSION, 4):
            raise ValueError("unsupported tensor/observation schema identity")
        if self.decision_context is None:
            raise ValueError("tensor schema v2 requires decision context")
        expected = _schema_digest(
            schema_version=self.schema_version,
            schema_id=self.schema_id,
            observation_schema_version=self.observation_schema_version,
            tokens=self.tokens,
            relationships=self.relationships,
            candidates=self.candidates,
            decision_context=self.decision_context,
        )
        if self.digest != expected:
            raise ValueError("tensor feature schema digest does not match its declarations")
        return self

    @classmethod
    def current(cls) -> TensorFeatureSchema:
        if cls._CURRENT is None:
            tokens = _token_schemas()
            relationships = _relationship_schemas()
            candidates = _candidate_schemas()
            decision_context = _decision_context_schema()
            digest = _schema_digest(
                schema_version=TENSOR_SCHEMA_VERSION,
                schema_id=TENSOR_SCHEMA_ID,
                observation_schema_version=4,
                tokens=tokens,
                relationships=relationships,
                candidates=candidates,
                decision_context=decision_context,
            )
            cls._CURRENT = cls(
                decision_context=decision_context,
                tokens=tokens,
                relationships=relationships,
                candidates=candidates,
                digest=digest,
            )
        assert cls._CURRENT is not None
        return cls._CURRENT

    def vectorize(
        self,
        observation: DecisionObservation,
        *,
        training: bool,
    ) -> VectorizedDecision:
        if observation.schema_version != self.observation_schema_version:
            raise ValueError("observation schema version is incompatible with tensor schema")
        if not observation.candidates:
            raise ValueError("candidate collection cannot be empty")
        tokens, relationships = _vectorize_graph(
            observation.state,
            token_by_kind=self._token_by_kind,
            relationship_by_kind=self._relationship_by_kind,
            training=training,
        )
        index_by_ref = {
            token.local_ref: index for index, token in enumerate(observation.state.tokens)
        }

        candidates: list[VectorizedCandidate] = []
        for candidate in observation.candidates:
            kind = candidate.candidate_id.kind
            schema = self._require_kind(self._candidate_by_kind, kind, "candidate")
            if training:
                declared = {feature.source for feature in schema.numeric}
                undeclared = {f"option_{key}" for key in candidate.features} - declared
                if undeclared:
                    raise ValueError(f"undeclared candidate extension fields: {sorted(undeclared)}")
            source = self._candidate_source(candidate)
            numeric, valid, categorical = self._values(schema, source, training=training)
            references, reference_valid = self._references(schema, source, index_by_ref)
            candidates.append(
                VectorizedCandidate(
                    kind=kind,
                    numeric=numeric,
                    numeric_valid=valid,
                    categorical=categorical,
                    references=references,
                    reference_valid=reference_valid,
                )
            )
        decision_context: VectorizedDecisionContext | None = None
        if self.decision_context is not None:
            numeric, valid, categorical = self._values(
                self.decision_context,
                {
                    "decision_kind": observation.decision_kind,
                    "input_request_type": observation.input_request_type,
                    "can_skip": observation.can_skip,
                    "semantic_role": observation.semantic_role.value,
                    **observation.request_numbers,
                },
                training=training,
            )
            decision_context = VectorizedDecisionContext(
                numeric=numeric,
                numeric_valid=valid,
                categorical=categorical,
            )
        return VectorizedDecision(
            decision_context=decision_context,
            tokens=tokens,
            relationships=relationships,
            candidates=tuple(candidates),
            candidate_ids=tuple(item.candidate_id for item in observation.candidates),
        )

    @staticmethod
    def _require_kind(
        by_kind: dict[str, RecordFeatureSchema], kind: str, record_type: str
    ) -> RecordFeatureSchema:
        try:
            return by_kind[kind]
        except KeyError as exc:
            raise ValueError(f"unknown {record_type} kind: {kind!r}") from exc

    @staticmethod
    def _candidate_source(candidate: EncodedCandidate) -> dict[str, object]:
        # Candidate IDs are inspected structurally, never converted to strings.
        identity = candidate.candidate_id.model_dump(
            mode="json", exclude={"schema_version", "kind"}
        )
        return {
            **identity,
            "selection": candidate.selection,
            "target_ref": candidate.target_ref,
            "features": candidate.features,
            **{f"option_{key}": value for key, value in candidate.features.items()},
        }

    @staticmethod
    def _values(
        schema: RecordFeatureSchema,
        values: Mapping[str, object],
        *,
        training: bool,
    ) -> tuple[tuple[float, ...], tuple[bool, ...], tuple[int, ...]]:
        if training and not schema.declared_sources.issuperset(values):
            unknown = set(values) - schema.declared_sources
            raise ValueError(f"undeclared {schema.kind} fields: {sorted(unknown)!r}")
        numeric_values: list[float] = []
        numeric_valid: list[bool] = []
        # The common cases inline, with _numeric's results; anything else
        # (lists, wrong types, non-finite) goes through _numeric and its errors.
        for source, code, missing, numeric_feature in schema.numeric_plan:
            raw = values.get(source)
            if raw is None:
                numeric_values.append(missing)
                numeric_valid.append(False)
                continue
            kind = type(raw)
            if (code == 1 and kind is int) or (code == 0 and kind is bool):
                numeric_values.append(float(raw))
                numeric_valid.append(True)
                continue
            if code == 2 and kind is float and math.isfinite(raw):
                numeric_values.append(raw)
                numeric_valid.append(True)
                continue
            value, valid = TensorFeatureSchema._numeric(numeric_feature, raw)
            numeric_values.append(value)
            numeric_valid.append(valid)
        for hashed_feature in schema.hashed:
            hashed = TensorFeatureSchema._hashed_string(
                hashed_feature, values.get(hashed_feature.source)
            )
            numeric_values.extend(hashed)
            numeric_valid.extend(True for _ in hashed)
        categorical_values: list[int] = []
        for feature in schema.categorical:
            raw = values.get(feature.source)
            categorical_values.append(
                feature.index_of.get(raw, 1)
                if type(raw) is str
                else TensorFeatureSchema._categorical(feature, raw)
            )
        return tuple(numeric_values), tuple(numeric_valid), tuple(categorical_values)

    @staticmethod
    def _numeric(feature: NumericFeature, raw: object) -> tuple[float, bool]:
        if raw is None:
            return float(feature.default), False
        if feature.policy == "COUNT":
            if not isinstance(raw, (dict, list)):
                raise ValueError(f"{feature.source} must be a collection for COUNT")
            return float(len(raw)), True
        if feature.policy != "DIRECT":
            if not isinstance(raw, list) or not raw:
                raise ValueError(f"{feature.source} must be a non-empty numeric list")
            numbers: list[float] = []
            for item in raw:
                if (
                    isinstance(item, bool)
                    or not isinstance(item, (int, float))
                    or not math.isfinite(item)
                ):
                    raise ValueError(f"{feature.source} contains malformed numeric values")
                numbers.append(float(item))
            if feature.policy == "SUM":
                return sum(numbers), True
            if feature.policy == "MEAN":
                return sum(numbers) / len(numbers), True
            return max(numbers), True
        if feature.dtype == "BOOLEAN":
            if not isinstance(raw, bool):
                raise ValueError(f"{feature.source} must be boolean")
            return float(raw), True
        if feature.dtype == "INTEGER":
            if isinstance(raw, bool) or not isinstance(raw, int):
                raise ValueError(f"{feature.source} must be an integer")
            return float(raw), True
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise ValueError(f"{feature.source} must be numeric")
        value = float(raw)
        if not math.isfinite(value):
            raise ValueError(f"{feature.source} must be finite")
        return value, True

    @staticmethod
    def _hashed_string(feature: HashedStringFeature, raw: object) -> tuple[float, ...]:
        if not isinstance(raw, str) or not raw:
            raise ValueError(f"{feature.source} must be a non-empty string")
        # Boundary symbols are tagged structures rather than user-representable
        # characters. Canonical JSON frames every code-point n-gram unambiguously.
        symbols: list[tuple[str, str]] = [("BOUNDARY", "START")]
        symbols.extend(("CHARACTER", character) for character in raw)
        symbols.append(("BOUNDARY", "END"))
        vector = [0.0] * feature.dimension
        for size in range(feature.min_n, feature.max_n + 1):
            for start in range(len(symbols) - size + 1):
                payload = json.dumps(
                    [feature.namespace, symbols[start : start + size]],
                    allow_nan=False,
                    ensure_ascii=False,
                    separators=(",", ":"),
                ).encode("utf-8")
                digest = hashlib.blake2b(payload, digest_size=feature.digest_size).digest()
                index = int.from_bytes(digest[:8], byteorder="big") % feature.dimension
                vector[index] += 1.0 if digest[8] & 1 else -1.0
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0.0:  # Defensive only: every non-empty ID emits boundary n-grams.
            raise ValueError(f"{feature.source} produced an empty hash vector")
        return tuple(value / norm for value in vector)

    @staticmethod
    def _categorical(feature: CategoricalFeature, raw: object) -> int:
        if raw is None:
            return 2
        if not isinstance(raw, str):
            raise ValueError(f"{feature.source} must be a string categorical value")
        return feature.index_of.get(raw, 1)

    @staticmethod
    def _references(
        schema: RecordFeatureSchema,
        values: Mapping[str, object],
        index_by_ref: dict[str, int],
    ) -> tuple[tuple[int, ...], tuple[bool, ...]]:
        indexes: list[int] = []
        valid: list[bool] = []
        for feature in schema.references:
            raw = values.get(feature.source)
            if raw is None:
                if feature.required:
                    raise ValueError(f"required reference {feature.source!r} is missing")
                indexes.append(-1)
                valid.append(False)
            elif not isinstance(raw, str) or raw not in index_by_ref:
                raise ValueError(f"reference {feature.source!r} does not identify a token")
            else:
                indexes.append(index_by_ref[raw])
                valid.append(True)
        return tuple(indexes), tuple(valid)


def _stable_value_schema_digest(
    *,
    schema_version: int,
    schema_id: str,
    observation_schema_version: int,
    graph_observation_schema_version: int,
    tokens: tuple[RecordFeatureSchema, ...],
    relationships: tuple[RecordFeatureSchema, ...],
    value_context: RecordFeatureSchema,
) -> str:
    payload = {
        "schema_version": schema_version,
        "schema_id": schema_id,
        "observation_schema_version": observation_schema_version,
        "graph_observation_schema_version": graph_observation_schema_version,
        "tokens": [item.model_dump(mode="json") for item in tokens],
        "relationships": [item.model_dump(mode="json") for item in relationships],
        "value_context": value_context.model_dump(mode="json"),
    }
    return hashlib.sha256(
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
    ).hexdigest()


class StableValueTensorSchema(_Frozen):
    """Candidate-free tensor declarations for stable value observations."""

    schema_version: StableValueTensorSchemaVersion = STABLE_VALUE_TENSOR_SCHEMA_VERSION
    schema_id: StableValueTensorSchemaID = STABLE_VALUE_TENSOR_SCHEMA_ID
    observation_schema_version: Literal[1] = 1
    graph_observation_schema_version: Literal[2] = 2
    value_context: RecordFeatureSchema
    tokens: tuple[RecordFeatureSchema, ...]
    relationships: tuple[RecordFeatureSchema, ...]
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    _CURRENT: ClassVar[StableValueTensorSchema | None] = None

    @cached_property
    def _token_by_kind(self) -> dict[str, RecordFeatureSchema]:
        return {item.kind: item for item in self.tokens}

    @cached_property
    def _relationship_by_kind(self) -> dict[str, RecordFeatureSchema]:
        return {item.kind: item for item in self.relationships}

    @model_validator(mode="after")
    def _valid_digest_and_kinds(self) -> StableValueTensorSchema:
        for collection in (self.tokens, self.relationships):
            kinds = [item.kind for item in collection]
            if len(kinds) != len(set(kinds)):
                raise ValueError("record schema kinds must be unique")
        identity = (
            self.schema_id,
            self.schema_version,
            self.observation_schema_version,
            self.graph_observation_schema_version,
        )
        if identity != (STABLE_VALUE_TENSOR_SCHEMA_ID, STABLE_VALUE_TENSOR_SCHEMA_VERSION, 1, 2):
            raise ValueError("unsupported stable-value tensor/observation schema identity")
        if self.value_context.kind != "STABLE_VALUE_CONTEXT":
            raise ValueError("stable-value tensor schema requires its value context")
        expected = _stable_value_schema_digest(
            schema_version=self.schema_version,
            schema_id=self.schema_id,
            observation_schema_version=self.observation_schema_version,
            graph_observation_schema_version=self.graph_observation_schema_version,
            tokens=self.tokens,
            relationships=self.relationships,
            value_context=self.value_context,
        )
        if self.digest != expected:
            raise ValueError("stable-value tensor schema digest does not match its declarations")
        # Unlike a configurable feature inventory, this release has one frozen
        # declaration set. Extensions require a distinct version/identity.
        if expected != STABLE_VALUE_TENSOR_SCHEMA_DIGEST:
            raise ValueError("unsupported declarations for the released stable-value tensor v3")
        return self

    @classmethod
    def current(cls) -> StableValueTensorSchema:
        if cls._CURRENT is None:
            # These are the exact graph declarations used by decision schema v3,
            # intentionally repeated without importing policy-only declarations.
            tokens = _token_schemas()
            relationships = _relationship_schemas()
            value_context = _value_context_schema()
            digest = _stable_value_schema_digest(
                schema_version=STABLE_VALUE_TENSOR_SCHEMA_VERSION,
                schema_id=STABLE_VALUE_TENSOR_SCHEMA_ID,
                observation_schema_version=1,
                graph_observation_schema_version=2,
                tokens=tokens,
                relationships=relationships,
                value_context=value_context,
            )
            cls._CURRENT = cls(
                value_context=value_context,
                tokens=tokens,
                relationships=relationships,
                digest=digest,
            )
        assert cls._CURRENT is not None
        return cls._CURRENT

    def vectorize(self, observation: StableValueObservation) -> VectorizedStableValue:
        if not isinstance(observation, StableValueObservation):
            raise TypeError("stable value vectorization requires StableValueObservation")
        if observation.schema_version != self.observation_schema_version:
            raise ValueError("stable value observation schema is incompatible with tensor schema")
        viewer = observation.state.viewer
        if (
            viewer.schema_version != 2
            or not viewer.private_hero_id
            or viewer.perspective_team not in {"RED", "BLUE"}
        ):
            raise ValueError("stable value observation requires viewer entitlement and perspective")
        # Value v1 rejects undeclared fields at both preparation and inference
        # boundaries; it does not inherit the legacy policy's permissive mode.
        tokens, relationships = _vectorize_graph(
            observation.state,
            token_by_kind=self._token_by_kind,
            relationship_by_kind=self._relationship_by_kind,
            training=True,
        )
        numeric, valid, categorical = TensorFeatureSchema._values(
            self.value_context,
            {"boundary_kind": observation.boundary_kind},
            training=True,
        )
        return VectorizedStableValue(
            tensor_schema_id=self.schema_id,
            tensor_schema_version=self.schema_version,
            tensor_schema_digest=self.digest,
            viewer=viewer,
            value_context=VectorizedValueContext(
                numeric=numeric,
                numeric_valid=valid,
                categorical=categorical,
            ),
            tokens=tokens,
            relationships=relationships,
        )


def expanded_numeric_width(schema: RecordFeatureSchema) -> int:
    """Return scalar columns after fixed-width hashed features are expanded."""
    return len(schema.numeric) + sum(feature.dimension for feature in schema.hashed)


__all__ = [
    "STABLE_VALUE_TENSOR_SCHEMA_DIGEST",
    "STABLE_VALUE_TENSOR_SCHEMA_ID",
    "STABLE_VALUE_TENSOR_SCHEMA_VERSION",
    "TENSOR_SCHEMA_ID",
    "TENSOR_SCHEMA_VERSION",
    "CategoricalFeature",
    "HashedStringFeature",
    "IgnoredFeature",
    "NumericFeature",
    "RecordFeatureSchema",
    "ReferenceFeature",
    "StableValueTensorSchema",
    "StableValueTensorSchemaID",
    "StableValueTensorSchemaVersion",
    "TensorFeatureSchema",
    "TensorSchemaID",
    "TensorSchemaVersion",
    "VectorizedCandidate",
    "VectorizedDecision",
    "VectorizedDecisionContext",
    "VectorizedRelationship",
    "VectorizedStableValue",
    "VectorizedToken",
    "VectorizedValueContext",
    "expanded_numeric_width",
]
