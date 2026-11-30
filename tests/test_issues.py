from mailroom import issue

ISSUE_01: str = "issues/issue-01.md"


def test_subject_length_counts_code_points() -> None:
    emoji_issue = issue.Issue(subject="👍🏽 Thanks for joining", preview="", body="")
    assert emoji_issue.subject_length == 21


def test_issue_01_has_one_link_to_the_steep_club() -> None:
    assert issue.Issue.from_file(ISSUE_01).links == [
        "https://kettlebird.example/steep-club"
    ]


def test_personalize_puts_ayesha_where_first_name_was() -> None:
    personal = issue.Issue.from_file(ISSUE_01).personalize("Ayesha")
    assert "Hi Ayesha," in personal.body
    assert "{{first_name}}" not in personal.body


def test_personalize_leaves_unsubscribe_url_as_it_is() -> None:
    personal = issue.Issue.from_file(ISSUE_01).personalize("Ayesha")
    assert "Unsubscribe: {{unsubscribe_url}}" in personal.body


def reasons_for(text: str) -> str:
    try:
        issue.Issue.from_text(text)
    except ValueError as error:
        return str(error)
    return "accepted"


def test_issue_01_is_accepted() -> None:
    assert issue.Issue.from_file(ISSUE_01).subject == "The Steep Club opens Monday"


def test_issue_without_a_subject_line_is_rejected() -> None:
    reasons = reasons_for("Hello there\nPreview: A preview\nBody text")
    assert "line 1 must start with 'Subject: '" in reasons


def test_issue_without_a_preview_line_is_rejected() -> None:
    reasons = reasons_for("Subject: A subject\nNo preview here\nBody text")
    assert "line 2 must start with 'Preview: '" in reasons


def test_empty_issue_is_rejected_with_reasons_not_a_crash() -> None:
    reasons = reasons_for("")
    assert "line 1 must start with 'Subject: '" in reasons
    assert "line 2 must start with 'Preview: '" in reasons
