"""Local 357 multipart storage, exact canonical identities, no SQL or game files."""
from datetime import datetime, timezone
from hashlib import sha256
import json

import pytest

from app.ingestion.adapters.auctionator import AuctionatorAdapter
from app.ingestion.saved_variables import FormatError
from app.local_capture.archive import CaptureError, capture_file
from app.local_capture.contracts import CANONICAL_VERSION, Origin, canonical_json, describe
from app.local_capture.decoder import CaptureAdapter
from test_auctionator_cbor import encode, literal, item


def parts(*chunks, market='PvP Horde', marker=b'true'):
    body=b','.join(b'['+str(i).encode()+b']='+literal(encode(chunk)) for i,chunk in enumerate(chunks,1))
    return b'AUCTIONATOR_PRICE_DATABASE={__dbversion=8,['+literal(market.encode())+b']={serialized='+marker+b','+body+b'}}'


def test_multipart_local_only_exact_values_and_economic_dedup(tmp_path):
    first={b'version':2,b'suffixes':True,b'gr:123:15':item(h={b'2500':42000000000},a={b'2500':2},m=42000000000)}
    second={b'456':item()}
    raw=parts(first,second)
    options=dict(serialized_codec='cbor-definite',market_mapping={'PvP Horde':'PvP'})
    decoded=CaptureAdapter().decode_bytes(raw,**options)
    assert decoded.source_hash==sha256(raw).hexdigest()
    assert decoded.native.input_format=='mixed'
    assert len(decoded.native.facts)==6
    assert {f.original_item_key for f in decoded.native.facts}=={'gr:123:15','456'}
    assert max(f.value for f in decoded.native.facts)==42000000000
    with pytest.raises(ValueError):
        AuctionatorAdapter().decode_bytes(raw,**options)
    source=tmp_path/'Auctionator.lua'
    source.write_bytes(raw)
    a=capture_file(source,tmp_path/'archive',**options)
    source.write_bytes(parts(second,first))
    b=capture_file(source,tmp_path/'archive',**options)
    assert a.metadata.capture_id!=b.metadata.capture_id
    assert a.metadata.market_sha256==b.metadata.market_sha256
    assert b.comparison.status=='equivalent'
    assert capture_file(source,tmp_path/'archive',**options).status=='duplicate'


def test_streamed_hash_matches_original_canonical_contract():
    raw=parts({b'version':2,b'suffixes':True,b'123':item()},market='PvP')
    decoded=CaptureAdapter().decode_bytes(raw,serialized_codec='cbor-definite')
    metadata=describe(decoded,source_bytes=len(raw),captured_at=datetime.now(timezone.utc),
                      origin=Origin(),source_version=None,serialized_codec='cbor-definite')
    facts=sorted((f.model_dump(mode='json') for f in decoded.native.facts),
                 key=lambda f:(f['market_key'],f['item_key'],-1 if f['scan_day'] is None else f['scan_day'],f['native_field']))
    payload=dict(contract=CANONICAL_VERSION,database_version=8,structure=decoded.native.manifest(),facts=facts)
    assert metadata.market_sha256==sha256(canonical_json(payload)).hexdigest()


@pytest.mark.parametrize('raw',[
    parts({b'123':item()},marker=b'false'),
    parts({b'123':item()},{b'123':item()}),
    parts({b'suffixes':False,b'123':item()}),
    parts({b'123':item()}).replace(b'[1]=',b'[2]='),
    parts({b'123':item()})[:-3],
    parts({b'123':item()}).replace(b'serialized=true',b'serialized=true,unexpected=true'),
])
def test_malformed_parts_are_never_published(tmp_path,raw):
    source=tmp_path/'Auctionator.lua'; source.write_bytes(raw)
    with pytest.raises(CaptureError):
        capture_file(source,tmp_path/'archive',serialized_codec='cbor-definite',market_mapping={'PvP Horde':'PvP'})
    assert not (tmp_path/'archive').exists()


def test_parts_require_explicit_codec_and_mapping():
    raw=parts({b'123':item()})
    with pytest.raises(ValueError):CaptureAdapter().decode_bytes(raw)
    with pytest.raises(ValueError):CaptureAdapter().decode_bytes(raw,serialized_codec='cbor-definite')


def test_shared_budget_still_bounds_all_chunks():
    adapter=CaptureAdapter();adapter.parse_budget_nodes=20
    with pytest.raises(FormatError):
        adapter.decode_bytes(parts({b'123':item()},{b'456':item()}),serialized_codec='cbor-definite',market_mapping={'PvP Horde':'PvP'})


def test_ingestion_limits_remain_independent():
    assert AuctionatorAdapter.max_observations is None
    assert AuctionatorAdapter.parse_budget_nodes is None
    assert CaptureAdapter.max_observations==2000000
    from app.local_capture.decoder import MAX_LOCAL_FACTS, MAX_LOCAL_PARSE_NODES, CaptureEvidence
    from app.ingestion.auctionator357 import Auctionator357Batch
    assert MAX_LOCAL_FACTS == 1000000
    assert MAX_LOCAL_PARSE_NODES == 4000000
    assert CaptureEvidence.projection_limit == 2000000
    assert Auctionator357Batch.model_fields['observations'].metadata[0].min_length == 1
    assert any(getattr(m, 'max_length', None) == 1000000 for m in Auctionator357Batch.model_fields['observations'].metadata)


def test_highest_without_minimum_has_two_projections_and_one_fact():
    raw = parts({b'version':2, b'suffixes':True, b'123':item(h={b'2500':100},l={},a={},m=99)}, market='PvP')
    adapter = CaptureAdapter()
    decoded = adapter.decode_bytes(raw, serialized_codec='cbor-definite')
    assert len(decoded.observations) == 3 and len(decoded.native.facts) == 2
    adapter.max_observations = 2
    with pytest.raises(FormatError, match='observation construction limit'):
        adapter.decode_bytes(raw, serialized_codec='cbor-definite')
