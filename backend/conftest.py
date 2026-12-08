# The test_*.py files next to this one are manual scripts that call live, paid APIs
# at import time. Never let pytest collect them; the offline suite lives in tests/.
collect_ignore_glob = ["test_*.py"]
