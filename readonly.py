"""Create a separate review-only patch from the pinned upstream patch."""
import hashlib,sys
from pathlib import Path
SHA='47939c8bec0cc920008b000f0eddd85bd96fc115cd413b603886f6af572ae6d3'
def transform(raw):
    if hashlib.sha256(raw).hexdigest()!=SHA:
        raise ValueError('Unexpected source revision')
    text=raw.decode()
    edits=[
        ('char want[64] = "userdata";','const char want[] = "ioslab";'),
        ('PE_parse_boot_argn("ufsroot", want, sizeof(want));','/* Lab target fixed. No root override. */'),
        ('uint32_t rw = 1;', 'const uint32_t rw = 0;'),
        ('PE_parse_boot_argn("ufsrw", &rw, sizeof(rw));','/* No write override. */'),
        ('su.writable = (rw != 0);','su.writable = false; (void)rw;'),
        ('PE_parse_boot_argn("veuxlog", &on, sizeof(on));','on = 0; /* No persistent log. */')]
    for old,new in edits:
        if text.count(old)!=1:
            raise ValueError(old)
        text=text.replace(old,new)
    return text
if __name__=='__main__':
    result=transform(Path(sys.argv[1]).read_bytes())
    with Path('review-only.patch').open('x') as f:
        f.write(result)
