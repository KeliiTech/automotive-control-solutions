"""Offline verification. File integrity does not prove ECU provenance."""
from pathlib import Path
import hashlib
import json
import re
from .acquisition import profile_digest, run
from .acquisition_sim import Fixture


def require(ok, field):
    if not ok:
        raise ValueError('acquisition mismatch: '+field)


def metadata(path, kind):
    file = Path(str(path)+'.'+kind+'.json')
    require(file.is_file() and not file.is_symlink() and file.stat().st_size < 1048576,kind)
    doc = json.loads(file.read_text(encoding='utf8'))
    require(isinstance(doc,dict),kind)
    return doc


def receipt_for(path):
    r = metadata(path,'receipt')
    require(r['mode']=='simulate' and r['source_kind']=='synthetic_test'
            and r['vehicle_io_performed'] is False, 'origin')
    require(re.fullmatch('[0-9a-f]{32}',r['run_id']), 'run id')
    require(r['profile_sha256']==profile_digest(expected_profile(r)), 'trusted fixture profile')
    return r


def expected_profile(r):
    if r.get('backend') == 'vcx-replay':
        from .acquisition_vcx import VcxFixture
        return VcxFixture.profile
    require(r.get('backend') in (None,'local-fixture','dell-rpc-fixture'), 'fixture backend')
    return Fixture.profile


def verify(path):
    path = Path(path)
    r = receipt_for(path)
    m = metadata(path,'manifest')
    p = expected_profile(r)
    require(r['transport']==p.transport_id, 'transport')
    require(r['status']=='simulated' and r['stage']=='verified', 'terminal state')
    require(m['schema']=='acs-firmware-acquisition/v1' and m['image_file']==path.name, 'schema/file')
    require(m['source']==p.source_kind and m['write_or_erase_performed'] is False, 'source')
    require(m['identity']==r['identity']==dict(p.expected_identity), 'identity')
    require(m['profile_id']==r['profile_id']==p.profile_id, 'profile')
    require(m['scope']==r['scope']==p.scope and m['coverage_evidence_ref']==p.coverage_evidence_ref
            and m['full_controller_image'] is True, 'scope')
    require(path.is_file() and not path.is_symlink(), 'regular binary')
    require(path.stat().st_size==m['size_bytes']==r['accepted_bytes']==r['expected_bytes']==p.full_image_size,'size')
    regions = m['regions']
    require(len(regions)==len(p.regions),'region count')
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for entry, region in zip(regions,p.regions):
            require(stream.tell()==region.image_offset, 'offset')
            for key in ('name','address','length','image_offset','memory_class','evidence_ref'):
                require(entry[key]==getattr(region,key),key)
            chunk = stream.read(region.length)
            require(len(chunk)==region.length and hashlib.sha256(chunk).hexdigest()==entry['sha256'], 'region hash')
            digest.update(chunk)
        require(not stream.read(1),'trailing bytes')
    require(digest.hexdigest()==m['sha256']==r['sha256'],'file hash')
    return dict(status='verified_simulation',verified_bytes=m['size_bytes'],verified_regions=len(regions),
                sha256=digest.hexdigest(),installed_original=False,vehicle_io_performed=False)


def restart_fixture(previous, output, emit):
    r = receipt_for(previous)
    require(r['status']=='incomplete' and r.get('backend')=='local-fixture','restartable fixture')
    require(Path(previous).resolve()!=Path(output).resolve(),'new output required')
    return run([Fixture.profile],Fixture(),output,emit,restarted_from=r['run_id'])
