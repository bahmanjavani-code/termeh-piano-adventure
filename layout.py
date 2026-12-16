"""Offline model. Inputs are synthetic inclusive block ranges, never disk paths."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Region:
    label:str
    start:int
    end:int

def inspect(parts, first, last, root_blocks):
    if any(type(x)!=int for x in (first,last,root_blocks)) or not (0<first<=last<2**64 and root_blocks>0):
        return 'invalid bounds'
    labels=set()
    prev=first-1
    if any(type(x.start)!=int or type(x.end)!=int for x in parts):
        return 'invalid range'
    for x in sorted(parts,key=lambda x:x.start):
        if not x.label.isascii() or not x.label.isidentifier() or len(x.label)>36:
            return 'invalid label'
        if x.label.lower() in labels:
            return 'duplicate'
        labels.add(x.label.lower())
        if not first<=x.start<=x.end<=last:
            return 'invalid range'
        if x.start<=prev:
            return 'overlap'
        prev=x.end
    if not {'userdata','boot_a','boot_b','super'} <= {x.label for x in parts}:
        return 'incomplete'
    lab=next((x for x in parts if x.label=='ioslab'),None)
    if lab is None:
        return 'no dedicated volume'
    # Upstream log ring plus its header, assuming 4096-byte blocks.
    if lab.end-lab.start+1 < root_blocks+1025:
        return 'insufficient space'
    return 'model only'

def choose(selection,layout,previous_failed=False):
    if previous_failed or selection!='ios' or layout!='model only':
        return 'HyperOS'
    return 'simulated iOS trial'
