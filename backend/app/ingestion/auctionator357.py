"""357 is explicit, trial-only native evidence; legacy/HTTP models stay at int32."""
from typing import Literal
from pydantic import Field
from app.ingestion.partial_contracts import PartialBatch
from app.local_capture.decoder import CaptureAdapter, CaptureObservation, MAX_LOCAL_FACTS


class Auctionator357Batch(PartialBatch):
    source_version: Literal["357"] = "357"
    dataset: Literal["real", "simulated", "stress_test", "launch"]
    observations: list[CaptureObservation] = Field(min_length=1, max_length=MAX_LOCAL_FACTS)


class Auctionator357Adapter(CaptureAdapter):
    source_versions = ("357",)

    def _batch_type(self, version):
        return Auctionator357Batch

    def load_bytes(self, raw, **context):
        context.setdefault("source_version", "357")
        return super().load_bytes(raw, **context)
