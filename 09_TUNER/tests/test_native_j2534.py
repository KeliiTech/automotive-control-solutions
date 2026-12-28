import json
from subprocess import CompletedProcess, TimeoutExpired
from unittest.mock import patch
import pytest
from acs_tuner import cli, native_j2534 as native


def test_guard():
    with patch('subprocess.run') as call:
        for mode in ('driver','standalone','send'):
            with pytest.raises(ValueError):
                native.probe(mode, confirmed=(mode!='standalone'))
        call.assert_not_called()


def test_driver(tmp_path,capsys):
    out=tmp_path/'driver.json'
    with patch('subprocess.run', return_value=CompletedProcess([],0,b'J2534_LIBRARY_OK|x86|10|GetLastError=0|no-device-open\r\n',b'')) as call:
        args=['j2534-check','driver','--receipt',str(out)]
        assert cli.main(args)==0
        rec=json.loads(out.read_text())
        assert not rec['adapter_verified'] and not rec['vehicle_io_performed']
        assert cli.main(args)==4
        call.assert_called_once()
        argv=call.call_args.args[0]
        assert 'CheckLibrary' in argv[-1] and 'Standalone' not in argv[-1]
        assert 'StrictHostKeyChecking=yes' in argv


def test_version():
    with patch('subprocess.run', return_value=CompletedProcess([],0,b'J2534_ADAPTER_VERSION|FW1|DLL2|04.04\r\n',b'')) as call:
        rec=native.probe('standalone',confirmed=True)
        assert rec['firmware']=='FW1' and rec['bus_opened'] is False
        assert 'Standalone' in call.call_args.args[0][-1]
        assert not rec['adapter_verified']


@pytest.mark.parametrize('bad',[b'',b'junk',b'J2534_ADAPTER_VERSION|X|X|wrong',b'J2534_ADAPTER_VERSION|A|B|04.04\nextra'])
def test_invalid(bad):
    with patch('subprocess.run',return_value=CompletedProcess([],0,bad,b'')):
        with pytest.raises(native.ProbeError):
            native.probe('standalone',confirmed=True)


def test_timeout(tmp_path):
    with patch('subprocess.run',side_effect=TimeoutExpired('ssh',30)) as call:
        out=tmp_path/'receipt.json'
        assert cli.main(['j2534-check','standalone','--confirm-usb-only','--receipt',str(out)])==4
        assert json.loads(out.read_text())['status']=='failed'
        call.assert_called_once()
