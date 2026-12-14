"""Point the databases at a throwaway directory before anything imports them."""
import os
import tempfile

os.environ["DW_SAVE_DIR"] = tempfile.mkdtemp(prefix="dw-test-")
