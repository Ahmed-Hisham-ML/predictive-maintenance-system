import pytest
from project import load_data, validate_data, calculate_statistics


def test_load_data():
    data = load_data("data/sensor_data.csv")

    assert isinstance(data, list)
    assert len(data) == 100

    for row in data:
        assert isinstance(row, dict)

    assert data[0] == {
        "motor_id": "M001",
        "timestamp": "2026-09-18 10:00",
        "temperature": "62.4",
        "vibration": "2.1",
        "current": "5.8",
        "rpm": "1480",
        "operating_hours": "1200.0",
    }

    with pytest.raises(FileNotFoundError):
        load_data("data/not_exist.csv")


def test_validate_data():
    data = [
        {
            "motor_id": "M001",
            "timestamp": "2026-09-18 10:00",
            "temperature": "62.4",
            "vibration": "2.1",
            "current": "5.8",
            "rpm": "1480",
            "operating_hours": "1200.0",
        }
    ]

    result = validate_data(data)

    assert isinstance(result, list)
    assert result[0]["temperature"] == 62.4
    assert result[0]["vibration"] == 2.1
    assert result[0]["current"] == 5.8
    assert result[0]["rpm"] == 1480
    assert result[0]["operating_hours"] == 1200.0

    data = [
        {
            "motor_id": "M001",
            "timestamp": "2026-09-18 10:00",
            "temperature": "62.4",
            "vibration": "2.1",
            "current": "5.8",
            "rpm": "1480",
        }
    ]

    with pytest.raises(ValueError):
        validate_data(data)

    data = [
        {
            "motor_id": "M011",
            "timestamp": "2026-09-18 10:00",
            "temperature": "62.4",
            "vibration": "2.1",
            "current": "5.8",
            "rpm": "1480",
            "operating_hours": "1200.0",
        }
    ]

    with pytest.raises(ValueError):
        validate_data(data)

    data = [
        {
            "motor_id": "M001",
            "timestamp": "2026/09/18 10:00",
            "temperature": "62.4",
            "vibration": "2.1",
            "current": "5.8",
            "rpm": "1480",
            "operating_hours": "1200.0",
        }
    ]

    with pytest.raises(ValueError):
        validate_data(data)

    data = [
        {
            "motor_id": "M001",
            "timestamp": "2026-09-18 10:00",
            "temperature": "abc",
            "vibration": "2.1",
            "current": "5.8",
            "rpm": "1480",
            "operating_hours": "1200.0",
        }
    ]

    with pytest.raises(ValueError):
        validate_data(data)

    data = [
        {
            "motor_id": "M001",
            "timestamp": "2026-09-18 10:00",
            "temperature": "62.4",
            "vibration": "35",
            "current": "5.8",
            "rpm": "1480",
            "operating_hours": "1200.0",
        }
    ]

    with pytest.raises(ValueError):
        validate_data(data)


def test_calculate_statistics():
    readings = [
        {
            "temperature": 70,
            "vibration": 2,
            "current": 5,
            "rpm": 1500,
        },
        {
            "temperature": 80,
            "vibration": 4,
            "current": 6,
            "rpm": 1400,
        },
        {
            "temperature": 90,
            "vibration": 6,
            "current": 7,
            "rpm": 1300,
        },
    ]

    result = calculate_statistics(readings)

    assert result["temperature"]["min"] == 70
    assert result["temperature"]["max"] == 90
    assert result["temperature"]["average"] == 80

    assert result["vibration"]["min"] == 2
    assert result["vibration"]["max"] == 6
    assert result["vibration"]["average"] == 4

    assert result["current"]["min"] == 5
    assert result["current"]["max"] == 7
    assert result["current"]["average"] == 6

    assert result["rpm"]["min"] == 1300
    assert result["rpm"]["max"] == 1500
    assert result["rpm"]["average"] == 1400