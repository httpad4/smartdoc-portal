import os
import tempfile

# Must be set before the app is imported.
os.environ["SMARTDOC_DATA_DIR"] = tempfile.mkdtemp(prefix="smartdoc-test-")
os.environ["SIM_SHEET_SECONDS"] = "0.05"
os.environ["MAX_LOGIN_FAILURES"] = "3"
