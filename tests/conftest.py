import os
import sys

# A modulok a repó gyökerében vannak (nincs csomag), így onnan importálunk.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
