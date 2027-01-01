import pytest

from rcp_task_acquisition.tasks.definitions import TaskTrialClassConfig, registered


@pytest.fixture
def unreg_task_cls_config(request):
    def method(cls_cfg):
        request.addfinalizer(lambda code=cls_cfg.code: registered.pop(code))

    return method


@pytest.fixture
def task_cls_config():
    task_trial_class_config = TaskTrialClassConfig(code="test", name="Test", path_part="test")
    try:
        yield task_trial_class_config
    finally:
        registered.pop(task_trial_class_config.code)


@pytest.fixture
def task(): ...


def test_raise_if_duplicate_task(task_cls_config):
    with pytest.raises(RuntimeError, match="already registered"):
        TaskTrialClassConfig(code=task_cls_config.code, name="", path_part="")


def test2(task_cls_config):
    pass
