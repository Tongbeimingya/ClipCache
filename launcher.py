"""Launcher script for ClipCache.

This is the entry point used by PyInstaller to build the standalone executable.
It imports the clipcache package and runs the main function.
"""

import sys
import os

# When running as a PyInstaller onefile, the clipcache package is bundled.
# We need to make sure Python can find it.
if getattr(sys, 'frozen', False):
    # PyInstaller sets sys._MEIPASS to the temp extraction directory
    bundle_dir = sys._MEIPASS  # type: ignore
    if bundle_dir not in sys.path:
        sys.path.insert(0, bundle_dir)

from clipcache.main import main

if __name__ == '__main__':
    main()
