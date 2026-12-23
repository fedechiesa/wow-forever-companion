"""Exact acquisition curves. Ordinary stacks are indivisible; commodities are not."""
from dataclasses import dataclass
from fractions import Fraction
from .advanced_models import OrderBook


def floor(value):
    return value.numerator // value.denominator if isinstance(value,Fraction) else value


def ceil(value):
    return -(-value.numerator // value.denominator) if isinstance(value,Fraction) else value


def exact(value):
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


@dataclass
class Acquisition:
    cost: int
    quantity: int
    used: list[tuple[int,int]]
    auction_ids: list[str]
    levels: list[str]
    marginal: Fraction


def acquire(book: OrderBook | None, quantity: int, used=None):
    if quantity == 0:return Acquisition(0,0,[],[],[],Fraction(0))
    if not book:return None
    used=used or {}
    needed=quantity
    cost=Fraction(0)
    total=0
    fills=[];ids=[];levels=[];marginal=Fraction(0)
    for i,level in enumerate(book.levels):
        available=level.quantity-used.get((book.item_key,i),0)
        if available<=0:continue
        take=min(needed,available) if level.divisible else available
        price=Fraction(int(level.unit_numerator),level.unit_denominator)
        cost+=price*take
        marginal=price
        total+=take;needed=max(0,needed-take)
        fills.append((i,take))
        if level.auction_id:ids.append(level.auction_id)
        levels.append(f"{take} × {exact(price)} copper/unidad")
        if not needed:
            return Acquisition(ceil(cost),total,fills,ids,levels,marginal)
    return None


def minimum(book):
    return min((Fraction(int(p.unit_numerator),p.unit_denominator) for p in book.levels),default=None) if book else None
