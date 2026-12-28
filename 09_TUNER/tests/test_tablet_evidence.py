import json
from unittest.mock import Mock,patch
import pytest
from acs_tuner import tablet_evidence as ev, cli
DiagnosticCapture = ev.capture.DiagnosticCapture


def test_identify(tmp_path):
    sock=Mock()
    info=b'VCX-NANO'.ljust(16,b' ')+b'PRIVATE!'+b'VCXA.BIN'.ljust(40,b' ')
    frame=ev.codec.frame_build(0,0x8c,0,b'\x00'+info)
    sock.recv.side_effect=[frame[:12],frame[12:]]
    path=tmp_path/'receipt.json'
    with patch.object(ev.socket,'create_connection',return_value=sock), patch.object(ev.time,'sleep'):
        assert cli.main(['vcx-check','--receipt',str(path)])==0
        assert cli.main(['vcx-check','--receipt',str(path)])==4
    sock.sendall.assert_called_once_with(bytes.fromhex('bb80008c000cbb'))
    sock.close.assert_called_once()
    assert 'PRIVATE' not in path.read_text()
    assert json.loads(path.read_text())['vehicle_io_performed'] is False


@pytest.mark.parametrize('reply',[b'',b'junk',b'VCX-NANO VCXA.BIN'])
def test_fail(reply):
    sock=Mock();sock.recv.side_effect=[reply,b'']
    with patch.object(ev.socket,'create_connection',return_value=sock),patch.object(ev.time,'sleep'):
        with pytest.raises((OSError,ValueError)):
            ev.info()
    assert sock.sendall.call_count==1
    sock.close.assert_called_once()


def test_evidence(tmp_path):
    folder=tmp_path/'private'
    rec=DiagnosticCapture(folder)
    rec._save(100,0x7e0,bytes.fromhex('0902'),[(150,0x7e8,b'I\x02SECRET')],{0x7e8})
    rec._save(200,0x7e0,bytes.fromhex('22f188'),[(250,0x7e8,bytes.fromhex('7f2231'))],{0x7e8})
    rec._save(300,0x7e0,bytes.fromhex('0904'),[],{0x7e8})
    report=ev.audit(folder)
    assert report['outcomes']==['positive','negative','no_response']
    assert 'SECRET' not in json.dumps(report)
    assert report['firmware_support_proven'] is False
    (folder/'00000001'/'0001-rx.bin').write_bytes(b'changed')
    with pytest.raises(ValueError):ev.audit(folder)


def test_empty(tmp_path):
    with pytest.raises(ValueError):ev.audit(tmp_path)
