"""Private context drafts and validation. No SQL, network, automatic approval or Lua copy."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pydantic import ValidationError
from app.local_capture.archive import _destination,_checked_path,_read_stable,_verify_entry,_mkdir,default_archive_directory
from app.ingestion.local_lineage import VerifiedLocalContext


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('draft','check'))
    parser.add_argument('--archive',type=Path)
    parser.add_argument('--capture-id')
    parser.add_argument('--source-version',choices=('341','357'))
    parser.add_argument('--context-file',type=Path)
    args=parser.parse_args(argv)
    try:
        if args.action=='check':
            if args.context_file is None:parser.error('check requires --context-file')
            VerifiedLocalContext.model_validate_json(_read_stable(args.context_file))
            print(json.dumps(dict(status='context_structurally_valid',identity_independently_verified=False,import_performed=False,next_step='offline preflight for exact archive SHA')))
            return 0
        import re
        if not args.capture_id or not re.fullmatch('[0-9a-f]{64}',args.capture_id) or not args.archive or not args.source_version:
            parser.error('draft requires --archive, full --capture-id and explicit --source-version')
        meta=_verify_entry(_checked_path(_destination(args.archive)/'captures'/args.capture_id))
        context=dict(contract='verified-local-capture-v1',serialized_codec=meta.selected_serialized_codec,
            provenance=dict(version=1,source_sha256=meta.capture_id,format_version=args.source_version,
                source_id=None,region=None,dataset=None,capture_phase=None,market_rulesets={m.market_key:m.ruleset for m in meta.markets},
                region_evidence_ref=None,market_evidence_ref=None,origin_evidence_ref=None,
                installed_client_build=None,capture_client_build=None,installed_addon_version=None,capture_addon_version=None,
                codec_producer='unverified',codec_producer_evidence_ref=None),
            market_identities={m.market_key:dict(economy=None,realm=None,faction=None,auction_house_scope=None,scope_evidence_ref=None) for m in meta.markets})
        output=default_archive_directory().parent/'contexts'
        _mkdir(output)
        target=_checked_path(output/(meta.capture_id+'.'+args.source_version+'.draft.json'))
        with target.open('x',encoding='utf-8') as stream:json.dump(context,stream,indent=2)
        print(json.dumps(dict(status='incomplete_draft_created',context_file=str(target),import_performed=False,
            required_evidence=['source observer alias and origin reference','technical region and reference','lifecycle dataset/phase for all retained content','economy/realm or connected-scope reference','AH shared/faction scope reference and faction when partitioned'],
            optional_unknown=['capture client build','capture addon version','codec producer; keep unverified without evidence'])))
        return 0
    except ValidationError as error:
        print(json.dumps(dict(status='incomplete_or_invalid',fields=sorted({'.'.join(map(str,e['loc'])) for e in error.errors()}),import_performed=False)))
        return 1
    except Exception:
        print(json.dumps(dict(status='blocked',reason='verify_archive_context_or_existing_draft_privately',import_performed=False)))
        return 1


if __name__=='__main__':raise SystemExit(main())
