"""ConductorSBN GUI - entry point."""
import os

# PyInstaller executes this script as __main__ during its module-collection
# phase to discover dynamic imports. Running the full GUI during a build would
# either crash (no audio device) or block (mainloop). We set
# _CONDUCTORSBN_ANALYSIS=1 in conductor.spec before Analysis() runs, and that
# env var is inherited by every subprocess PyInstaller spawns, so the guard
# below reliably skips the launch during build time without affecting normal
# use or the frozen exe.
if __name__ == "__main__" and not os.environ.get("_CONDUCTORSBN_ANALYSIS"):
    from gui.app import main
    main()
