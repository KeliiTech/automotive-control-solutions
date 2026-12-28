"""Tablet identity only and offline audit of opt-in diagnostic PDU folders."""
from contextlib import closing
from hashlib import sha256
from importlib.util import spec_from_file_location, module_from_spec
import json
import os
from pathlib import Path
import socket
import time
from .acquisition import utc
from .acquisition_vcx import _codec as codec


_spec = spec_from_file_location('acs_capture',Path(__file__).resolve().parents[3]/'obd-dash'/'vcx_capture.py')
capture = module_from_spec(_spec)
_spec.loader.exec_module(capture)


def info():
    # No license operation, session, channel, firmware exchange or retry.
    parser = codec.FrameParser()
    with closing(socket.create_connection(('127.0.0.1',35002),timeout=3)) as sock:
        time.sleep(0.5)
        start = time.monotonic()
        sock.sendall(bytes.fromhex('bb80008c000cbb'))
        total = 0
        while total < 4096:
            remaining = 4 - (time.monotonic()-start)
            if remaining <= 0:
                raise TimeoutError('GetInfo deadline')
            sock.settimeout(remaining)
            chunk = sock.recv(4096-total)
            if not chunk:
                raise ConnectionError('bridge closed')
            total += len(chunk)
            frames = parser.feed(chunk)
            if parser.bad_csum or parser.noise or len(frames)>1:
                raise ValueError('invalid envelope')
            if not frames:
                continue
            frame = frames[0]
            if len(frame)!=70 or frame[:5]!=bytes((128,0,codec.OP_GETINFO,0,codec.STATUS_OK)):
                raise ValueError('unexpected GetInfo')
            block=frame[5:-1]
            if b'VCX-NANO' not in block or b'VCXA.BIN' not in block:
                raise ValueError('unexpected adapter')
            return dict(status='adapter_identified',device='VCX-NANO',image_label='VCXA.BIN',
                        info_bytes=len(block),wire_bytes=total,checksum_valid=True,
                        elapsed_ms=round((time.monotonic()-start)*1000))
        raise ValueError('response too large')


def check(args):
    try:
        with args.receipt.open('x') as stream:
            result=dict(started_at=utc(),vehicle_io_performed=False,channel_opened=False,
                        transport='tablet-binary-vcx',operation='GetInfo')
            try:
                result.update(info())
            except (OSError,ValueError) as exc:
                result.update(status='failed',error=type(exc).__name__)
            result['finished_at']=utc()
            json.dump(result,stream,sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        if json.loads(args.receipt.read_text())!=result:
            raise ValueError('receipt mismatch')
    except (OSError,ValueError) as exc:
        print(json.dumps(dict(status='receipt_error',error=type(exc).__name__)))
        return 4
    print(json.dumps(result))
    return 0 if result['status']=='adapter_identified' else 4


def require(ok):
    if not ok:
        raise ValueError('invalid or incomplete diagnostic evidence')


def read(path,limit):
    require(not path.is_symlink() and path.is_file())
    with path.open('rb') as stream:
        data=stream.read(limit+1)
    require(0<len(data)<=limit)
    return data


def audit(directory):
    require(not directory.is_symlink() and directory.is_dir())
    entries=sorted(directory.iterdir())
    require(entries)
    outcomes=[]
    inventory=sha256()
    counts={}
    for i,folder in enumerate(entries,1):
        require(folder.name==f'{i:08d}' and not folder.is_symlink() and folder.is_dir())
        manifest=read(folder/'manifest.json',1048576)
        inventory.update(sha256(manifest).digest())
        doc=json.loads(manifest)
        require(doc['format']=='iso15765-pdu-v1')
        events=doc['events']
        require(isinstance(events,list) and events and len(list(folder.iterdir()))==len(events)+1)
        responses=set()
        for j,event in enumerate(events):
            direction='rx' if j else 'tx'
            require(event['direction']==direction and event['file']==f'{j:04d}-{direction}.bin')
            data=read(folder/event['file'],4128)
            require(len(data)==event['size'] and sha256(data).hexdigest()==event['sha256'])
            addr=event['can_id']
            stamp=event['unix_ns']
            require(type(addr) is int and 0<=addr<=2047 and type(stamp) is int and stamp>0)
            if not j:
                tx,request,sent=addr,data,stamp
                prefix=capture._prefix(request)
                require(prefix is not None)
                key=request.hex()
                counts[key]=counts.get(key,0)+1
            else:
                require(stamp>=sent and (tx==0x7df or addr==tx+8))
                if data.startswith(prefix):
                    responses.add('positive')
                else:
                    require(len(data)==3 and data[:2]==bytes((127,request[0])))
                    responses.add('pending' if data[2]==120 else 'negative')
        outcomes.append('+'.join(sorted(responses)) or 'no_response')
    return dict(status='recorded_files_consistent',exchanges=len(entries),outcomes=outcomes,
                request_counts=counts,manifest_set_sha256=inventory.hexdigest(),
                firmware_support_proven=False,vehicle_io_performed=False)


def audit_cli(args):
    try:
        print(json.dumps(audit(args.directory)))
        return 0
    except (ValueError,TypeError,KeyError,OSError,RecursionError):
        print(json.dumps(dict(status='invalid_or_incomplete',vehicle_io_performed=False)))
        return 4
