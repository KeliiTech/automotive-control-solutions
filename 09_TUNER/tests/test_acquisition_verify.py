import json
from pathlib import Path
import pytest
from acs_tuner.acquisition import run
from acs_tuner.acquisition_sim import Fixture
from acs_tuner.acquisition_verify import verify, restart_fixture


def acquire(tmp_path):
    p = tmp_path/'source.bin'
    run([Fixture.profile], Fixture(), p, lambda _:None)
    return p


def test_verify_cli(tmp_path,capsys):
    from acs_tuner.cli import main
    path=acquire(tmp_path)
    assert main(['firmware-verify',str(path)])==0
    assert json.loads(capsys.readouterr().out)['installed_original'] is False
    assert main(['firmware-verify',str(tmp_path/'missing')])==4


def test_verify(tmp_path):
    result = verify(acquire(tmp_path))
    assert result['verified_bytes']==20 and result['verified_regions']==2
    assert not result['installed_original']


@pytest.mark.parametrize('doc,key,value',[
    ('manifest','sha256','x'), ('manifest','source','live_ecu'),
    ('manifest','address',1),('manifest','image_offset',5),('manifest','length',9),
    ('manifest','region_hash','x'), ('receipt','accepted_bytes',19),
    ('receipt','status','incomplete'),('receipt','vehicle_io_performed',True),
    ('receipt','profile_sha256','wrong')])
def test_tamper(tmp_path,doc,key,value):
    p=acquire(tmp_path)
    meta=Path(str(p)+'.'+doc+'.json')
    d=json.loads(meta.read_text())
    if key in ('address','image_offset','length','region_hash'):
        d['regions'][0]['sha256' if key=='region_hash' else key]=value
    else:
        d[key]=value
    meta.write_text(json.dumps(d))
    with pytest.raises(ValueError):
        verify(p)


def test_restart(tmp_path):
    p=tmp_path/'lost.bin'
    def cancel(e):
        if e['accepted_bytes']==10 and e['status']=='running':
            raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        run([Fixture.profile], Fixture(), p, cancel)
    assert not p.exists()
    receipt=Path(str(p)+'.receipt.json')
    before=receipt.read_bytes()
    new=tmp_path/'restart.bin'
    rec=restart_fixture(p,new,lambda e:None)
    assert rec['restarted_from']==json.loads(before)['run_id']
    assert verify(new)['verified_bytes']==20 and receipt.read_bytes()==before
    with pytest.raises(ValueError):
        restart_fixture(new,tmp_path/'another.bin',lambda e:None)
