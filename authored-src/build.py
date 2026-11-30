"""Build the authored architecture fragment from this directory's sources (spec 2026-10-05-triage-pages-goal R15).

  pipeline.py  - architecture/, by pipeline.py: the diagram with open issues pinned (pin table in the
                 script; a pin whose issue closed drops off and is named under the diagram), plus the nine
                 2026-10-02 diagram versions as tabs.

The history page no longer has authored fragments built here: the 2026-10-02 closing order, origins
analysis and history are the frozen archive history/archive/2026-10-02.html (spec 2026-11-30-history-page-ux
R11), kept by hand.

Run from anywhere: python3 build.py   (then: fr triage architecture render ...)
"""
import os, runpy, sys, traceback

HERE = os.path.dirname(os.path.abspath(__file__))

try:
    runpy.run_path(os.path.join(HERE, "pipeline.py"), run_name="__main__")
except Exception:
    sys.exit(f"{traceback.format_exc()}\nbuild.py: pipeline.py failed (above); architecture/pipeline.html was not rebuilt.")
