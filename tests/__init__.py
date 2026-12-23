import os

# the tests' own runs stay out of the person's run log (tests/test_runlog.py turns it on)
os.environ.setdefault("TWIT_RUN_LOG", "0")
