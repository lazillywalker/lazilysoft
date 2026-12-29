"""Exercise secret-tool protocol without accessing a live keyring."""
from pathlib import Path
import os,sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
with tempfile.TemporaryDirectory() as t:
    os.environ['HOME']=t
    import vault
    f=Path(t)/'test-tool'
    f.write_text("""#!/bin/sh
case "$1" in
store) cat > "$HOME/test-store";;
lookup) cat "$HOME/test-store";;
esac
""")
    f.chmod(0o700)
    vault.TOOL=str(f)
    k=vault.key()
    vault.key.cache_clear()
    assert vault.key()==k and len(k)==32
    vault.key.cache_clear()
    (Path(t)/'test-store').unlink()
    try: vault.key()
    except RuntimeError: print('key unavailable: stopped as expected')
    else: raise AssertionError
