from rcp_task_acquisition.tasks import bases


class CalibrationTask(bases.StimulusBase):
    """Calibration"""

    def __init__(self, base_vars):
        # do not remove:
        super().__init__(**base_vars)  # NB: notice the **base_vars

    # need nothing else for now. only using StimulusBase
