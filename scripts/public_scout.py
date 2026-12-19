"""Compatibility entry point for the isolated public keyword scout."""
from general_scout import scout
import sys

if __name__=='__main__':
    if len(sys.argv)!=2: raise ValueError('one public paper query required')
    scout(sys.argv[1])
