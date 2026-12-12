# NB: using for now on purposed imports in this __init__.py
# given that registers the tasks in/with TaskTrialClassConfig.

from . import calibrate


def _make_sub_imports():
    from ..tasks import NaturalisticSpeech

    del NaturalisticSpeech


_make_sub_imports()
