import time
from .firmware_acquisition import ProfileNotReady
from .firmware_acquisition import FirmwareReadPermit, UdsUploadReader

def select(profiles, identity, transport_id):
    matches = [p for p in profiles if p.transport_id == transport_id
               and p.expected_identity and not p.blockers()
               and all(v and identity.get(k) == v for k,v in p.expected_identity)]
    if len(matches) != 1:
        raise ProfileNotReady('need exactly one matching ready profile')
    profile = matches[0]
    end = -1
    for r in sorted(profile.regions, key=lambda r:r.address):
        if r.address < end:
            raise ProfileNotReady('overlapping physical addresses')
        end = r.address + r.length
    offset = 0
    for r in sorted(profile.regions, key=lambda r:r.image_offset):
        if r.image_offset != offset:
            raise ProfileNotReady('non-contiguous image layout')
        offset += r.length
    return profile


def collect(profile, identity, grant, factory, progress=None, *, deadline=None):
    select([profile], identity, profile.transport_id)
    total = 0

    def accepted(count):
        nonlocal total
        total += count
        if progress:
            progress(total)

    def check(timeout):
        if deadline is not None and time.monotonic() + timeout > deadline:
            raise TimeoutError('insufficient transfer budget')

    profile.require_ready(identity)
    grant.require(profile, identity)
    results = []
    for region in profile.regions:
        permit = FirmwareReadPermit(profile, region, grant, identity)
        reader = UdsUploadReader(factory(permit), profile, region, grant, identity, permit=permit)
        results.append(reader.read_region(accepted=accepted, before_send=check))
    return results

from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import uuid
from .firmware_acquisition import assemble_image_export, export_binary_create_only


def utc():
    return datetime.now(timezone.utc).isoformat()


def save(path, record):
    with path.open('x', encoding='utf8') as stream:
        json.dump(record, stream, sort_keys=True, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    if json.loads(path.read_text()) != record:
        raise IOError('receipt readback mismatch')


def profile_digest(profile):
    return hashlib.sha256(json.dumps(asdict(profile),sort_keys=True).encode()).hexdigest()


def run(profiles, backend, destination, emit, *, restarted_from=None):
    # Hardware factories are deliberately not registered until reviewed.
    from .acquisition_sim import Fixture
    from .acquisition_j2534 import DellFixture
    providers = {Fixture: 'local-fixture', DellFixture: 'dell-rpc-fixture'}
    if type(backend) not in providers:
        from .acquisition_vcx import VcxFixture
        providers[VcxFixture] = 'vcx-replay'
    if type(backend) not in providers or not profiles or any(
            p.source_kind != 'synthetic_test' or p.blockers() for p in profiles):
        raise ProfileNotReady('no approved provider for this acquisition')
    path = Path(destination).resolve(strict=False)
    if 'vehicles' in path.parts or Path(destination).is_symlink():
        raise ValueError('simulation requires a separate output path')
    receipt = Path(str(path)+'.receipt.json')
    if any(os.path.lexists(x) for x in (path, receipt, Path(str(path)+'.manifest.json'))):
        raise FileExistsError('acquisition output occupied')
    record = dict(run_id=uuid.uuid4().hex, mode='simulate', source_kind='synthetic_test',
                  vehicle_io_performed=False, transport=backend.name, started_at=utc(),
                  backend=providers[type(backend)], status='running',
                  accepted_bytes=0, expected_bytes=0, blocks=0)
    if restarted_from is not None:
        record['restarted_from'] = restarted_from
    start = time.monotonic()
    with Path(str(path)+'.events.jsonl').open('x') as events:
        def event(**updates):
            record.update(updates, updated_at=utc())
            public = {k:record[k] for k in ('run_id','mode','status','accepted_bytes',
                      'expected_bytes','updated_at','sha256','error') if k in record}
            events.write(json.dumps(public)+'\n')
            events.flush()
            emit(public)

        def progress(count):
            event(accepted_bytes=count, blocks=record['blocks']+1)

        try:
            event(stage='open')
            with backend as channel:
                record['stage'] = 'identify'
                identity = channel.identify()
                profile = select(profiles, identity, channel.name)
                record['stage'] = 'grant'
                grant = channel.grant(profile)
                grant.require(profile, identity)
                digest = profile_digest(profile)
                event(stage='transfer',identity=identity,profile_id=profile.profile_id,
                      profile_sha256=digest,method=grant.method,p2_star_s=grant.p2_star_timeout_s,
                      expected_bytes=sum(r.length for r in profile.regions))
                results = collect(profile,identity,grant,channel.transport,progress,deadline=start+30)
                record['stage'] = 'close'
            record['stage'] = 'assembly'
            image = assemble_image_export(profile,results)
            record['stage'] = 'export'
            binary, manifest = export_binary_create_only(image,path)
            record.update(binary=str(binary),manifest=str(manifest),scope=image.scope,
                          sha256=image.sha256,stage='verified',status='simulated')
        except BaseException as exc:
            record.update(status='incomplete',error=type(exc).__name__)
            raise
        finally:
            record.update(updated_at=utc(),elapsed_s=time.monotonic()-start)
            save(receipt,record)
            event()
    return json.loads(receipt.read_text())
