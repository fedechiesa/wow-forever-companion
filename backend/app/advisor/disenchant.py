"""Reviewed Forever tables only. Classic/generic midpoint tables are not installed."""
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction


@dataclass(frozen=True)
class Outcome:
    probability: Fraction
    materials: tuple[tuple[str,int],...]


@dataclass(frozen=True)
class VerifiedDisenchantTable:
    item_id: int
    build: str
    context: str
    source_url: str
    verified_at: datetime
    outcomes: tuple[Outcome,...]
    quality: str
    enchanting_required: int = 1
    covered_variant_keys: tuple[str,...] = ()

    def __post_init__(self):
        if (not self.source_url.startswith("https://") or not self.build or self.verified_at.tzinfo is None or self.enchanting_required<1
                or sum((o.probability for o in self.outcomes),Fraction(0)) != 1
                or any(o.probability<=0 or not o.materials or any(q<=0 for _,q in o.materials) for o in self.outcomes)):
            raise ValueError("complete, dated, versioned Forever probability distribution required")


# Empty deliberately: reviewed sources mix Classic fallback, tiny empirical
# samples and unknown Salvager/build contexts. No public write endpoint can mark
# a probability table verified. Add independently reviewed item/build/context
# records here, with tests, before enabling a shuffle or green purchase.
VERIFIED_TABLES: tuple[VerifiedDisenchantTable,...] = ()


def lookup(item_key,policy,tables=VERIFIED_TABLES):
    iid=int(item_key.split(":")[1] if item_key.startswith(("g:","gr:","p:")) else item_key)
    return next((t for t in tables if t.item_id==iid and t.context==policy.disenchant_context and t.build==policy.forever_build
                 and (item_key==str(iid) or item_key in t.covered_variant_keys)),None)
