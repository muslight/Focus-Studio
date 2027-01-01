import sys,os,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent.resolve()))
import test
from localvoice import data_folder
with tempfile.TemporaryDirectory() as tmp:
    app=Path(tmp)/'Program Files'/'Focus Studio'
    app.mkdir(parents=True)
    assert data_folder(app)==app
    (app/'machine-install.txt').touch()
    for name in ['Пользователь 1','User 2']:
        base=Path(tmp)/name
        os.environ['LOCALAPPDATA']=str(base)
        old=base/'Programs'/'Focus Studio'
        old.mkdir(parents=True)
        (old/'workspace.json').write_text('{"offset":2,"gain":7}')
        (old/'localvoice.json').write_text('{}')
        (old/'studio_fx.json').write_text('{"old":1}')
        (old/'chair-1.png').touch()
        dest=base/'Focus Studio'
        dest.mkdir()
        (dest/'studio_fx.json').write_text('{}')
        assert data_folder(app)==dest
        assert (dest/'studio_fx.json').read_text()=='{}'
        assert (dest/'workspace.json').read_text()==(old/'workspace.json').read_text()
        assert not (dest/'chair-1.png').exists()
    source=(Path(__file__).parent/'test.py').read_text('utf8')
    source=source.replace("        VoicePanel.__init__.__defaults__=", "        (Path(tmp)/'machine-install.txt').touch()\n        VoicePanel.__init__.__defaults__=")
    source=source.replace("if __name__=='__main__':","if False:")
    exec(source)
    ui()
    assert 'offset' not in (dest/'workspace.json').read_text()
    assert 'rnMix' in (dest/'localvoice.json').read_text()
    assert (old/'localvoice.json').read_text()=='{}'
    print('Two accounts, old settings migration, no mask, app folder isolation OK')
