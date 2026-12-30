"""The home screen's library (overlay/opt/ps5-on-ps4/lib) on a PC: HOME is a throwaway folder, so
nothing here reads or writes the real one."""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["HOME"] = tempfile.mkdtemp(prefix="emufive-test-home-")
sys.path.insert(0, os.path.join(ROOT, "overlay/opt/ps5-on-ps4/lib"))
