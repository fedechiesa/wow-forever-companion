"""Bounded native local evidence, independent of SQL INTEGER storage limits.

Authentic SavedVariables contain integer prices above 2**31-1. Keep their exact
values locally; importing still constructs the unchanged PartialBatch contract.
Availability, bucket indices, depth and byte limits remain unchanged. Local
multipart evidence has separate bounded fact/node budgets; ingestion does not.
"""
from dataclasses import replace
from typing import Annotated, ClassVar

from pydantic import Field, model_validator

from app.ingestion.adapters.auctionator import AuctionatorAdapter
from app.ingestion.native_exports import NativeExportEvidence, NativeFact
from app.ingestion.partial_contracts import PartialObservation
from app.ingestion.saved_variables import CBORReader, FormatError, MAX_DEPTH

MAX_LOCAL_FACTS = 1_000_000
# h-without-l produces a separate fallback observation in addition to its fact.
# A valid archive can therefore exceed one million projected observations while
# retaining fewer than one million immutable native facts.
MAX_LOCAL_OBSERVATIONS = 2_000_000
MAX_LOCAL_PARSE_NODES = 4_000_000

MAX_CAPTURE_PRICE = 2**63 - 1
MAX_CAPTURE_AVAILABILITY = 2**31 - 1
CaptureValue = Annotated[int, Field(strict=True, ge=0, le=MAX_CAPTURE_PRICE)]


def bounded_availability(observation):
    if observation.statistic == "daily_max_available" and observation.value > MAX_CAPTURE_AVAILABILITY:
        raise ValueError("native availability exceeds local capture limit")
    return observation


class CaptureObservation(PartialObservation):
    value: CaptureValue

    @model_validator(mode="after")
    def availability_limit(self):
        return bounded_availability(self)


class CaptureFact(NativeFact):
    value: CaptureValue

    @model_validator(mode="after")
    def availability_limit(self):
        return bounded_availability(self)

    def observation(self, **updates):
        fields = self.model_dump(include=set(PartialObservation.model_fields))
        fields.update(updates)
        return CaptureObservation.model_validate(fields)


class CaptureEvidence(NativeExportEvidence):
    projection_limit: ClassVar[int] = MAX_LOCAL_OBSERVATIONS
    facts: list[CaptureFact] = Field(min_length=1, max_length=MAX_LOCAL_FACTS)


class CaptureAdapter(AuctionatorAdapter):
    """Literal readers/validators plus local-only multipart storage and budgets."""
    observation_type = CaptureObservation
    fact_type = CaptureFact
    evidence_type = CaptureEvidence

    # Local evidence only. Ingestion keeps its original 200k / 1M limits.
    max_observations = MAX_LOCAL_OBSERVATIONS
    parse_budget_nodes = MAX_LOCAL_PARSE_NODES

    def decode_bytes(self, raw, **options):
        self._parts_seen = False
        decoded = super().decode_bytes(raw, **options)
        if self._parts_seen:
            decoded = replace(decoded, native=decoded.native.model_copy(update={"input_format": "mixed"}))
        return decoded

    def _prepare_variables(self, variables, *, budget, serialized_codec):
        db = variables.get("AUCTIONATOR_PRICE_DATABASE")
        if not isinstance(db, dict):
            return variables

        def unpack(value, depth=0):
            if depth > MAX_DEPTH:
                raise FormatError("local serialized nesting limit exceeded")
            if isinstance(value, bytes):
                if serialized_codec != "cbor-definite":
                    raise FormatError("serialized parts require explicit cbor-definite profile")
                self._parts_seen = True
                value = CBORReader(value, budget=budget).parse()
            if not isinstance(value, dict):
                raise FormatError("expected local realm table")
            if b"serialized" in value:
                if value[b"serialized"] is not True:
                    raise FormatError("invalid serialized marker")
                indices = [k for k in value if k != b"serialized"]
                if (not indices or any(type(k) is not int for k in indices)
                        or sorted(indices) != list(range(1, len(indices)+1))):
                    raise FormatError("serialized parts must be contiguous")
                self._parts_seen = True
                merged = {}
                for index in sorted(indices):
                    part = unpack(value[index], depth+1)
                    if set(merged).intersection(part):
                        raise FormatError("colliding serialized part keys")
                    merged.update(part)
                return merged
            result = dict(value)
            if b"suffixes" in result:
                if result.pop(b"suffixes") is not True:
                    raise FormatError("invalid suffixes marker")
            return result

        # Markers describe storage; original bytes, variant spellings and all
        # l/h/a/m remain intact. No realm/faction/region identity is inferred.
        normalized = {}
        for key, value in db.items():
            if key == b"__dbversion":
                normalized[key] = value
            elif isinstance(value, bytes):
                if serialized_codec != "cbor-definite":
                    normalized[key] = value  # Existing decoder emits its guard.
                    continue
                inspected = CBORReader(value, budget=budget).parse()
                if isinstance(inspected, dict) and ({b"serialized", b"suffixes"} & set(inspected)):
                    self._parts_seen = True
                    normalized[key] = unpack(inspected)
                else:
                    normalized[key] = value  # Preserve the legacy input_format.
            else:
                normalized[key] = unpack(value)
        return {**variables, "AUCTIONATOR_PRICE_DATABASE": normalized}
