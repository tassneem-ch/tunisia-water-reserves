"""
Shared folder locations for the pipeline scripts.

Every script resolves paths from its own location, so the repository can be
cloned anywhere and the scripts still find the data.
"""
import os

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPTS_DIR)

DATA = os.path.join(ROOT, "data")
RAW = os.path.join(DATA, "raw")           # files exactly as pulled from sources
PROCESSED = os.path.join(DATA, "processed")  # files derived by this pipeline
DOCS = os.path.join(ROOT, "docs")         # generated reports / notes

for _d in (RAW, PROCESSED, DOCS):
    os.makedirs(_d, exist_ok=True)
