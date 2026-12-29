import numpy as np

SPLIT_NAMES = ["train", "validation", "test"]


def split_motors(motor_ids, faulty_ids, seed=0, fractions=(0.6, 0.2, 0.2)):
    """Give every MOTOR to train, validation or test (never split a motor).

    Faulty and healthy motors are split separately, so every part gets the
    same share of faulty motors.
    """
    rng = np.random.default_rng(seed)
    assignment = {}

    faulty = sorted(m for m in motor_ids if m in faulty_ids)
    healthy = sorted(m for m in motor_ids if m not in faulty_ids)

    for group in (faulty, healthy):
        shuffled = [str(m) for m in rng.permutation(group)]

        first_cut = round(len(shuffled) * fractions[0])
        second_cut = first_cut + round(len(shuffled) * fractions[1])

        for position, motor_id in enumerate(shuffled):
            if position < first_cut:
                assignment[motor_id] = "train"
            elif position < second_cut:
                assignment[motor_id] = "validation"
            else:
                assignment[motor_id] = "test"

    return assignment
