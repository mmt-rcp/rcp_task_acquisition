from __future__ import annotations

import os
import random

from rcp_task_acquisition.tasks.NBack import configs as cfg
from rcp_task_acquisition.utils.constants import CODE_DIR
from rcp_task_acquisition.utils.enums import Answer
from rcp_task_acquisition.utils.logger import get_logger

logger = get_logger(__name__)


LETTERS = ["D", "F", "H", "J", "K", "L", "M", "S", "T", "V"]

PARAMS = {
    # "reps_per_trial":0, # Number of reps to do of all stimuli
    # "randomSeed":0 ,# Random seed
    # "nBackDegree" :1 ,# What is the N in N-Back?
    "ISITime": 2.5,  # How long is ISI
    "stimTime": 0.5,  # time stimulus is on in seconds,
}

IMAGES_DIR = os.path.join(CODE_DIR, "tasks", "NBack", "stimuli")

matchKey = "m"

one_back_instructions = "If the letter matches the previous letter"
two_back_instructions = "If the letter matches the letter shown 2 letters ago"

one_back_str = "1-back"
two_back_str = "2-back"

one_back_secondary_instructions = "If the letter is different from the letter shown 2 letters ago"
two_back_secondary_instructions = "If the letter is different from the letter shown 2 letters ago"


def _is_practice_block(trial_num: int) -> bool:
    """
    Determine if this is a practice block based on trial count.
    Practice blocks have 10 trials, experimental blocks have 21-23 trials.

    Args:
        trial_num: Number of trials in the block

    Returns:
        True if this is a practice block, False otherwise
    """
    return trial_num == 10


def _all_stimuli_paths() -> list[str]:
    # """Return the list of all available stimuli paths (length = STIMULI_COUNT)."""
    # base = cfg.RESOURCES_DIR / "stimuli"
    # paths = [base / f"attneave_{i}.png" for i in range(1, cfg.STIMULI_COUNT + 1)]
    # missing = [p for p in paths if not p.exists()]
    # if missing:
    #     logger.error(f"Missing stimuli files: {', '.join(str(m) for m in missing)}")
    #     raise FileNotFoundError(f"Missing stimuli files: {', '.join(str(m) for m in missing)}")
    return LETTERS  # paths


def _exec_step1_2(total_trials, n_back_level) -> tuple[list[int], list[int]]:
    # Step 1: Generate random sequence using available stimuli (1-10)
    sequence_numbers = [random.randint(1, cfg.STIMULI_COUNT) for _ in range(total_trials)]

    # Step 2: Identify targets automatically based on n-back rule
    target_positions: list[int] = []
    for pos in range(n_back_level, len(sequence_numbers)):
        if sequence_numbers[pos] == sequence_numbers[pos - n_back_level]:
            target_positions.append(pos)

    return sequence_numbers, target_positions


def _exec_step4(cfg, sequence_numbers) -> bool:
    """Return True if too many repeats"""
    has_too_many_repeats = False
    for i in range(len(sequence_numbers) - cfg.MAX_CONSECUTIVE_REPEATS):
        # Check if stimulus repeats more than allowed consecutive times
        consecutive_same = True
        for j in range(1, cfg.MAX_CONSECUTIVE_REPEATS + 1):
            if sequence_numbers[i] != sequence_numbers[i + j]:
                consecutive_same = False
                break
        if consecutive_same:
            has_too_many_repeats = True
            break
    return has_too_many_repeats


def _create_deterministic_sequence(
    n_back_level: int, total_trials: int
) -> tuple[list[str], list[Answer]]:
    """
    Generate deterministic stimulus sequence with exact target count and repetition constraints.

    This function creates sequences that have exactly TARGETS_PER_BLOCK targets and ensures
    no stimulus repeats more than MAX_CONSECUTIVE_REPEATS times consecutively.

    Args:
        n_back_level: The n-back level (1, 2, or 3)
        total_trials: Total number of trials in the sequence

    Returns:
        Tuple containing stimulus paths and corresponding answer sequence
    """
    all_paths = _all_stimuli_paths()
    stimulus_paths: list[str] = []
    answers: list[Answer] = []

    while True:  # Keep generating until valid sequence found
        # step 1 + 2 :
        sequence_numbers, target_positions = _exec_step1_2(total_trials, n_back_level)

        # Step 3: Validate exact target count requirement
        if len(target_positions) != cfg.TARGETS_PER_BLOCK:
            continue  # Regenerate if wrong number of targets

        # Step 4: Validate consecutive repetition constraint
        if _exec_step4(cfg, sequence_numbers):
            continue

        # Step 5: Valid sequence found - convert to paths and generate answers
        stimulus_paths.extend(
            all_paths[num - 1] for num in sequence_numbers
        )  # Convert 1-based to 0-based indexing

        for pos in range(len(sequence_numbers)):
            if pos < n_back_level:
                answers.append(Answer.NOGO)  # First n positions cannot be evaluated
            elif pos in target_positions:
                answers.append(Answer.SAME)  # This is a target (match)
            else:
                answers.append(Answer.DIFFERENT)  # This is a non-target
        logger.info(
            "Generated deterministic %s-back sequence: %s targets in %s trials",
            n_back_level,
            len(target_positions),
            total_trials,
        )
        break
    return stimulus_paths, answers


def _create_practice_sequence(
    n_back_level: int, total_trials: int
) -> tuple[list[str], list[Answer]]:
    """
    Generate deterministic stimulus sequence for practice blocks with 3 targets.

    This function creates practice sequences that have exactly 3 targets and ensures
    no stimulus repeats more than MAX_CONSECUTIVE_REPEATS times consecutively.

    Args:
        n_back_level: The n-back level (1, 2, or 3)
        total_trials: Total number of trials in the sequence (typically 10)

    Returns:
        Tuple containing stimulus paths and corresponding answer sequence
    """
    all_paths = _all_stimuli_paths()

    stimulus_paths: list[str] = []
    answers: list[Answer] = []

    while True:  # Keep generating until valid sequence found
        # Step 1: Generate random sequence using available stimuli (1-10)
        sequence_numbers, target_positions = _exec_step1_2(total_trials, n_back_level)

        # Step 3: Validate exact target count requirement (3 for practice)
        if len(target_positions) != 3:
            continue  # Regenerate if wrong number of targets

        # Step 4: Validate consecutive repetition constraint
        if _exec_step4(cfg, sequence_numbers):
            continue

        # Step 5: Valid sequence found - convert to paths and generate answers
        stimulus_paths = [
            all_paths[num - 1] for num in sequence_numbers
        ]  # Convert 1-based to 0-based indexing
        answers = []

        for pos in range(len(sequence_numbers)):
            if pos < n_back_level:
                answers.append(Answer.NOGO)  # First n positions cannot be evaluated
            elif pos in target_positions:
                answers.append(Answer.SAME)  # This is a target (match)
            else:
                answers.append(Answer.DIFFERENT)  # This is a non-target

        break
    logger.info(
        "Generated practice %s-back sequence: %s targets in %s trials",
        n_back_level,
        len(target_positions),
        total_trials,
    )
    return stimulus_paths, answers


def pull_stimuli_1back(trial_num: int) -> tuple[list[str], list[Answer]]:
    """
    Generate deterministic stimulus sequence for 1-back tasks.

    Creates sequences with exactly TARGETS_PER_BLOCK targets for experimental blocks (21 trials)
    or 3 targets for practice blocks (10 trials), and validates that no stimulus repeats
    more than MAX_CONSECUTIVE_REPEATS times consecutively.

    Args:
        trial_num: Number of trials to prepare

    Returns:
        Tuple containing stimulus paths and answer sequence
    """
    # Check if this is a practice block
    if _is_practice_block(trial_num):
        logger.info("Detected 1-back practice block with %s trials", trial_num)
        return _create_practice_sequence(1, trial_num)

    # Regular experimental block
    expected_trials = cfg.NON_TARGETS_BASE + cfg.TARGETS_PER_BLOCK + 1  # 14 + 6 + 1 = 21

    if trial_num != expected_trials:
        logger.warning(
            "1-back expects %s trials, got %s. Using deterministic generation anyway.",
            expected_trials,
            trial_num,
        )

    return _create_deterministic_sequence(1, trial_num)


def pull_stimuli_2back(trial_num: int) -> tuple[list[str], list[Answer]]:
    """
    Generate deterministic stimulus sequence for 2-back tasks.

    Creates sequences with exactly TARGETS_PER_BLOCK targets for experimental blocks (22 trials)
    or 3 targets for practice blocks (10 trials), and validates that no stimulus repeats
    more than MAX_CONSECUTIVE_REPEATS times consecutively.

    Args:
        trial_num: Number of trials to prepare

    Returns:
        Tuple containing stimulus paths and answer sequence
    """
    # Check if this is a practice block
    if _is_practice_block(trial_num):
        logger.info("Detected 2-back practice block with %s trials", trial_num)
        return _create_practice_sequence(2, trial_num)

    # Regular experimental block
    expected_trials = cfg.NON_TARGETS_BASE + cfg.TARGETS_PER_BLOCK + 2  # 14 + 6 + 2 = 22

    if trial_num != expected_trials:
        logger.warning(
            "2-back expects %s trials, got %s. Using deterministic generation anyway.",
            expected_trials,
            trial_num,
        )

    return _create_deterministic_sequence(2, trial_num)
