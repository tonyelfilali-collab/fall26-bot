"""Spring 2027 credit applications watch (architect, 25 Dec): closed / open / unknown."""
from __future__ import annotations

import credit_form_watch as cfw
import health_check

HEAD = "<html><head><script>var x = 'credit requests are now closed';</script></head><body>"
TITLE = "<div>FutureEval Participation and Credits Form</div><p>This form collects applications for LLM credits.</p>"
CLOSED = ("<div>Do you want to apply for free LLM credits? UPDATE: Credit requests are <b>now closed</b>"
          " for the Fall season. We plan to reopen applications a few weeks before the next season starts.</div>")
CLOSED_PAGE = HEAD + TITLE + CLOSED.replace("<b>now closed</b>", "now closed") + "</body></html>"
OPEN_PAGE = HEAD.replace("credit requests are now closed", "") + TITLE + "<div>Do you want to apply for free LLM credits?</div></body></html>"


def test_closed_while_the_sentence_is_there():
    assert cfw.form_state(CLOSED_PAGE) == cfw.CLOSED_STATE


def test_sentence_split_by_tags_and_entities_still_closed():
    page = HEAD + TITLE + "<p>Credit&nbsp;requests are <span>now</span> closed</p></body></html>"
    assert cfw.form_state(page) == cfw.CLOSED_STATE


def test_open_when_the_form_is_there_without_the_sentence():
    assert cfw.form_state(OPEN_PAGE) == cfw.OPEN_STATE


def test_text_only_inside_a_script_does_not_count():
    page = "<script>credit requests are now closed</script>" + TITLE
    assert cfw.form_state(page) == cfw.OPEN_STATE


def test_unknown_for_another_page_or_a_fetch_failure():
    assert cfw.form_state("<html>Sign in - Google Accounts</html>") == cfw.UNKNOWN_STATE

    def boom():
        raise RuntimeError("down")

    assert cfw.check(boom)[0] == cfw.UNKNOWN_STATE


def test_health_closed_is_ok_and_opens_no_issue():
    report, issues = health_check.Report(), []
    health_check.check_credit_form(report, look=lambda: cfw.check(lambda: CLOSED_PAGE),
                                   notify=lambda t, b: issues.append(t) or True)
    assert report.ok == ["Spring 2027 credit applications: still closed (participation form)"]
    assert not report.warnings and not issues


def test_health_open_warns_and_opens_one_issue():
    report, issues = health_check.Report(), []
    health_check.check_credit_form(report, look=lambda: cfw.check(lambda: OPEN_PAGE),
                                   notify=lambda t, b: issues.append(t) or True)
    assert issues == [health_check.CREDIT_FORM_ISSUE_TITLE]
    assert len(report.warnings) == 1 and "OPEN" in report.warnings[0]
    assert not report.red


def test_health_unknown_warns_without_an_issue():
    report, issues = health_check.Report(), []
    health_check.check_credit_form(report, look=lambda: (cfw.UNKNOWN_STATE, "form not readable (RuntimeError)"),
                                   notify=lambda t, b: issues.append(t) or True)
    assert len(report.warnings) == 1 and not issues and not report.red


def test_the_real_form_text_of_25_dec_reads_closed():
    text = ("FutureEval Participation and Credits Form This form is used to ... collect applications for "
            "LLM credits from all participants. Do you want to apply for free LLM credits? UPDATE: Credit "
            "requests are now closed for the Fall season. We plan to reopen applications a few weeks before "
            "the next season starts.")
    assert cfw.form_state(text) == cfw.CLOSED_STATE
