import os
import tempfile

STATE = tempfile.TemporaryDirectory()
os.environ["WELLNEXA_STATE"] = STATE.name
os.environ["WELLNEXA_NO_WORKER"] = "1"
os.environ["WELLNEXA_TESTING"] = "1"
os.environ.pop("WELLNEXA_DEMO", None)
os.environ.pop("WELLNEXA_ENV", None)
