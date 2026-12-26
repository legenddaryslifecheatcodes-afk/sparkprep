import os

# The Open House (open_house.py) follows the real clock. Keep it off for the test run so the paywall tests mean the
# same thing on any day; test_open_house.py turns it on itself.
os.environ["OPEN_HOUSE"] = "off"

# The free AI helper (free_ai.py) is a real service. Tests never call it; test_free_ai.py uses a stand-in.
os.environ["FREE_AI_URL"] = ""
