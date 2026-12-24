"""Starts the onboarding engine that is bundled with this plugin.

This file stays readable for old Python versions, so that it can say what is wrong.
"""

import os
import shutil
import subprocess
import sys

MINIMUM = (3, 10)
NEWER = ["python3.14", "python3.13", "python3.12", "python3.11", "python3.10"]


def main():
    if sys.version_info < MINIMUM:
        for name in NEWER:
            found = shutil.which(name)
            if found:
                command = [found, os.path.abspath(__file__)] + sys.argv[1:]
                if os.name == "posix":  # one process, so that stopping it stops the wizard
                    os.execv(found, command)
                return subprocess.call(command)
        sys.stderr.write("Stopped: BioT onboarding needs Python 3.10 or later\n")
        return 2
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from biot_onboard.cli import main as run

    return run()


if __name__ == "__main__":
    sys.exit(main())
