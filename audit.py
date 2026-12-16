"""Read-only source review. No USB access or execution of upstream code."""
import json,sys
from pathlib import Path
def audit(root):
    storage='xnu/patches/0008-storage-and-firmware.patch'
    touch='xnu/patches/0012-input.patch'
    rules={
      'model_in_readme':('README.md','2201116PG'),
      'android_data_target':('README.md','flash userdata'),
      'current_boot_target':('README.md','flash boot_b'),
      'default_root':(storage,'want[64] = "userdata"'),
      'root_selector':(storage,'PE_parse_boot_argn("ufsroot"'),
      'log_relative_to_root':(storage,'su.first_block + su.nblocks - VEUX_LOG_BLOCKS'),
      'reader_fixed_data':('tools/veux-log-pull.sh','by-name/userdata'),
      'goodix_code':(touch,'#define TOUCH_GOODIX'),
      'fts_code':(touch,'#define TOUCH_FTS')}
    results={}
    for key,(path,token) in rules.items():
        f=root/path
        results[key]=dict(file=path,lines=[i for i,line in enumerate(f.read_text().splitlines(),1) if token in line] if f.is_file() else None)
    return {'device':'2201116PG','slot_at_observation':'b','decision':'HOLD','evidence':results}
if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
