import mailroom


def test_subject_length_counts_code_points():
    assert mailroom.subject_length("👍🏽 Thanks for joining") == 21
