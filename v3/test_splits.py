from splits import split_motors

MOTORS = [f"M{n:03d}" for n in range(11, 1011)]
FAULTY = set(MOTORS[:80])


def test_every_motor_gets_exactly_one_part():
    assignment = split_motors(MOTORS, FAULTY)

    assert set(assignment) == set(MOTORS)
    assert set(assignment.values()) == {"train", "validation", "test"}


def test_parts_have_the_wanted_sizes():
    assignment = split_motors(MOTORS, FAULTY)

    sizes = {
        part: sum(1 for value in assignment.values() if value == part)
        for part in ("train", "validation", "test")
    }

    assert sizes == {"train": 600, "validation": 200, "test": 200}


def test_every_part_has_the_same_share_of_faulty_motors():
    assignment = split_motors(MOTORS, FAULTY)

    faulty = {
        part: sum(1 for m, value in assignment.items() if value == part and m in FAULTY)
        for part in ("train", "validation", "test")
    }

    assert faulty == {"train": 48, "validation": 16, "test": 16}


def test_the_split_is_reproducible_and_depends_on_the_seed():
    first = split_motors(MOTORS, FAULTY, seed=1)

    assert first == split_motors(MOTORS, FAULTY, seed=1)
    assert first != split_motors(MOTORS, FAULTY, seed=2)


def test_the_order_of_the_input_does_not_matter():
    assert split_motors(MOTORS, FAULTY) == split_motors(list(reversed(MOTORS)), FAULTY)
