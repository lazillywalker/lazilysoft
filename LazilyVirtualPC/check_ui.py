"""Construct the GTK controls without presenting a window or accessing a VM."""
from unittest.mock import patch
from test_transfer import main, Path, Mock, tempfile, json, LIB
from exchange_ui import Exchange, set_target, target_for
G=main.G
with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)
    key='e'*32
    app=G.Window()
    app.key=key
    app.transferring=False
    app.settings={}
    app.prefs=root/'settings.json'
    app.pcs={key:dict(title='Mint test',folder=temp)}
    set_target(app,root)
    app.settings=main.get(app.prefs)
    assert target_for(app)==root
    for p in sorted((LIB/'locales').glob('*.json')):
        app.t=json.loads(p.read_text()).__getitem__
        with patch.object(Exchange,'show_all',lambda self:None):
            w=Exchange(app)
        w.get_child().show_all()
        w.select([app.prefs])
        assert w.send.get_sensitive()
        w.select([])
        assert not w.send.get_sensitive()
        print(p.stem, w.get_child().get_preferred_size()[1].width, w.get_child().get_preferred_size()[1].height)
        w.destroy()
    app.destroy()
print('GTK OK')
with tempfile.TemporaryDirectory() as temp, patch.object(main,'HOME',Path(temp)), patch.object(main.App,'show_all'), patch.object(main.App,'diag'), patch.object(main.App,'refresh'), patch.object(Exchange,'show_all'):
    app=main.App()
    assert not app.center.get_sensitive()
    app.pcs[key]=dict(title='Test',folder=temp)
    set_target_mock=patch('exchange_ui.target_for',return_value=Path(temp))
    with set_target_mock:
        for lang in ('ja','en','ko','de'):
            app.lang=lang
            app.build(key)
            assert app.center.get_sensitive()
            app.center.clicked()
            assert app.exchange_window.target==Path(temp)
            app.exchange_window.destroy()
    app.destroy()
print('Main window OK')
