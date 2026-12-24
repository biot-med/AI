"""Your algorithm. The plugin calls `analyze` for every new analysis.

It may use up to 15 minutes, and only the Python standard library. A larger one runs in your own
cloud: then call it from here.
"""

from biot import NotReady


class Unreadable(Exception):
    """The input cannot be used. The text says why, without data of the patient."""


def analyze(content, version):
    """`content`: the bytes of the input file. `version`: the number that the analysis names.

    Return what you found:
        {"finding": "detected", "confidence": 92.5, "explanation": "..."}
    `finding` is detected, not_detected or inconclusive. `confidence` is a number from 0 to 100.
    """
    raise NotReady("your algorithm, in analyze() of algorithm.py")
