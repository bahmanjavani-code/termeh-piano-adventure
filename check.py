from readonly import transform
from pathlib import Path
import sys,subprocess
raw=Path(sys.argv[1]).read_bytes()
out=transform(raw)
assert len(raw.splitlines())==len(out.splitlines())
assert 'const char want[] = "ioslab"' in out
assert 'su.writable = false;' in out
assert 'on = 0; /* No persistent log.' in out
for arg in ('ufsroot','ufsrw','veuxlog'):
    assert 'PE_parse_boot_argn("'+arg+'"' not in out
for bad in (b'',raw+b'X'):
    try: transform(bad)
    except ValueError: continue
    raise AssertionError('accepted unknown revision')
subprocess.run(['git','apply','--numstat'],input=out.encode(),check=True,stdout=subprocess.DEVNULL)
print('PASS: 9 source checks and patch parsing. No kernel build or phone test.')
