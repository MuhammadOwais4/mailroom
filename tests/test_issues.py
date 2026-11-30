from mailroom import issue


def test_subject_length_counts_code_points() -> None:
    assert issue.subject_length("👍🏽 Thanks for joining") == 21
