import os
from pathlib import Path

from rcp_task_acquisition.utils.constants import CODE_DIR


_accepted_images_ext = (
    ".jpg",
    ".jpeg",
    ".png",
)


IMG_DIR = Path(CODE_DIR, "tasks", "NaturalisticSpeech", "stimuli")
NON_IMAGE_TASKS = [
    "Personal Narrative-Live Event",
    "Procedural Description-PB&J",
    "Passage Reading-Grandfather",
    "Passage Reading-Rainbow",
]


IMAGE_PATHS = list(imp for imp in IMG_DIR.glob("*") if imp.name.endswith(_accepted_images_ext))
