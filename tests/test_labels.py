"""The three labels on synthetic verifier and tool answers."""
import pytest

from auditloop.labels import aggregate, fixability_of, severity_of
from auditloop.schemas import ChecklistItem, ItemParams, RawVerdict


def item(check="A2", priority="critical", **params):
    if check == "A2":
        params.setdefault("element", "closes the door")
    return ChecklistItem(id=f"{check}.1", check_id=check, kind="must", text="q", priority=priority, evidence="panel", params=ItemParams(**params))


def raw(source, status, visibility="seen_clearly", **kw):
    return RawVerdict(item_id=kw.pop("item_id", "A2.1"), source=source, status=status, visibility=visibility, evidence="e", **kw)


@pytest.mark.parametrize("priority,status,state,expected", [
    ("critical", "fail", "confident", "error"), ("critical", "fail", "uncertain", "error"),
    ("major", "fail", "confident", "error"), ("major", "fail", "uncertain", "warning"),
    ("minor", "fail", "confident", "warning"), ("major", "fail", "not_observable", "info"),
    ("critical", "pass", "confident", "info"),
])
def test_severity_table(priority, status, state, expected):
    assert severity_of(priority, status, state) == expected


def test_uncertainty_from_visibility_without_tool():
    assert aggregate(item(), [raw("A/verifier", "fail")], []).uncertainty_state == "confident"
    assert aggregate(item(), [raw("A/verifier", "fail", "partially_seen")], []).uncertainty_state == "uncertain"
    v = aggregate(item(), [raw("A/verifier", "fail", "not_observable")], [])
    assert v.uncertainty_state == "not_observable" and v.severity == "info"


def test_dialogue_is_decided_by_the_two_unprimed_hearings():
    a1 = item("A1", line="x", language="en")
    primed = raw("A/verifier", "pass", item_id="A1.1")  # the specialist knows the line; its answer does not decide
    hearing = lambda source, status, wer: raw(source, status, item_id="A1.1", value=wer)
    v = aggregate(a1, [primed, hearing("tool/asr", "fail", 1.0), hearing("tool/hearing", "fail", 0.8)], [])
    assert v.status == "fail" and v.uncertainty_state == "confident" and v.deviation == 0.8 and v.severity == "error"
    v = aggregate(a1, [primed, hearing("tool/asr", "fail", 1.0), hearing("tool/hearing", "pass", 0.0)], [])
    assert v.status == "pass" and v.uncertainty_state == "uncertain"
    v = aggregate(a1, [primed, hearing("tool/asr", "pass", 0.0), hearing("tool/hearing", "pass", 0.0)], [])
    assert v.status == "pass" and v.uncertainty_state == "confident"
    v = aggregate(a1, [primed, hearing("tool/asr", "uncertain", 0.25), hearing("tool/hearing", "uncertain", 0.25)], [])
    assert v.status == "fail" and v.uncertainty_state == "uncertain"


def test_c2_intensity_mean_decides():
    c2 = item("C2", priority="major", target_interval=(0, 1))
    v = aggregate(c2, [raw("C/verifier", "pass", item_id="C2.1", face_intensity=3, voice_intensity=2)], [])
    assert v.status == "fail" and v.deviation == 1.5 and v.severity == "error"


def test_fixability_prior_and_history():
    assert fixability_of("A1", "fail", []) == "prompt_fixable"
    assert fixability_of("A1", "fail", ["fail", "fail", "fail"]) == "prompt_fixable"  # failing alone is not enough
    assert fixability_of("A1", "fail", ["fail"], failed_targeted=1) == "prompt_fixable"
    assert fixability_of("A1", "fail", ["fail", "fail"], failed_targeted=2) == "backend_limited"  # two revisions aimed at it
    assert fixability_of("A2", "fail", ["pass", "fail"]) == "retry_fixable"
    assert fixability_of("B5", "fail", []) == "backend_limited"


def test_no_evidence_is_an_error():
    with pytest.raises(ValueError):
        aggregate(item(), [], [])


def test_two_readings_that_differ_make_the_item_uncertain():
    both = [raw("B/verifier", "fail", item_id="B1.1"), raw("B/verifier2", "fail", item_id="B1.1")]
    split = [raw("B/verifier", "pass", item_id="B1.1"), raw("B/verifier2", "fail", item_id="B1.1")]
    major, critical = item("B1", "major"), item("B1", "critical")
    v = aggregate(major, both, [])
    assert v.status == "fail" and v.uncertainty_state == "confident" and v.severity == "error" and v.signals.order_swap_agree is True
    v = aggregate(major, split, [])
    assert v.status == "fail" and v.uncertainty_state == "uncertain" and v.severity == "warning" and not v.blocks()
    assert aggregate(critical, split, []).blocks()  # a critical item blocks even when only one reading fails
    assert aggregate(major, split[:1], []).signals.order_swap_agree is None


def test_the_reading_before_a_release_is_a_third_vote():
    major, critical = item("B1", "major"), item("B1", "critical")
    passed = [raw("B/verifier", "pass", item_id="B1.1"), raw("B/verifier2", "pass", item_id="B1.1")]
    split = [raw("B/verifier", "pass", item_id="B1.1"), raw("B/verifier2", "fail", item_id="B1.1")]
    confirm = lambda status: [raw("B/confirm", status, item_id="B1.1")]
    v = aggregate(major, passed + confirm("fail"), [])  # one of three: reported, uncertain, a warning
    assert v.status == "fail" and v.uncertainty_state == "uncertain" and v.severity == "warning" and not v.blocks()
    assert aggregate(critical, passed + confirm("fail"), []).blocks()  # a critical item blocks on one failing reading
    v = aggregate(major, split + confirm("fail"), [])  # two of three: the failure stands
    assert v.uncertainty_state == "confident" and v.blocks()
    assert not aggregate(major, passed + confirm("pass"), []).blocks()


def test_morphing_and_lip_sync_never_block():
    for check in ("B2", "B5"):
        v = aggregate(item(check, "major"), [raw("B/verifier", "fail", item_id=f"{check}.1"), raw("B/verifier2", "fail", item_id=f"{check}.1")], [])
        assert v.status == "fail" and v.severity == "warning" and not v.blocks()


def test_two_failed_targeted_revisions_make_an_item_backend_limited():
    from auditloop.labels import feedback_sheet
    from auditloop.schemas import Checklist
    a2 = item()
    cl = Checklist(shot_id="X", prompt="p", script_spans=[], items=[a2], conflicts=[], author="test")
    fails = [raw("A/verifier", "fail"), raw("A/verifier2", "fail")]
    first = feedback_sheet(cl, fails, {"A2.1": ["fail"]}, 1, "s", 0.0, {}, ["A2.1"])
    second = feedback_sheet(cl, fails, {"A2.1": ["fail", "fail"]}, 2, "s", 0.0, {"A2.1": 1}, ["A2.1"])
    reroll = feedback_sheet(cl, fails, {"A2.1": ["fail", "fail"]}, 2, "s", 0.0, {"A2.1": 1}, [])
    assert first.verdicts[0].fixability != "backend_limited"
    assert second.verdicts[0].fixability == "backend_limited" and len(second.unfixable()) == 1
    assert reroll.verdicts[0].fixability != "backend_limited"  # a re-roll aims at nothing


def test_intensity_fails_with_the_emotion_item():
    from auditloop.labels import feedback_sheet
    from auditloop.schemas import Checklist
    c1 = ChecklistItem(id="C1.1", check_id="C1", kind="must", text="stunned (surprise)", priority="major", evidence="panel", params=ItemParams())
    c2 = ChecklistItem(id="C2.1", check_id="C2", kind="must", text="clear to strong", priority="major", evidence="panel", params=ItemParams(target_interval=(2, 3)))
    cl = Checklist(shot_id="X", prompt="p", script_spans=[], items=[c1, c2], conflicts=[], author="test")
    strong = dict(face_intensity=3, voice_intensity=2)
    raws = [raw("C/verifier", "fail", item_id="C1.1"), raw("C/verifier2", "fail", item_id="C1.1"),
            raw("C/verifier", "pass", item_id="C2.1", **strong), raw("C/verifier2", "pass", item_id="C2.1", **strong)]
    sheet = feedback_sheet(cl, raws, {}, 0, "s", 0.0)
    assert sheet.verdict("C2.1").status == "fail" and sheet.verdict("C2.1").blocks()
    ok = [raw("C/verifier", "pass", item_id="C1.1"), raw("C/verifier2", "pass", item_id="C1.1")] + raws[2:]
    assert feedback_sheet(cl, ok, {}, 0, "s", 0.0).verdict("C2.1").status == "pass"
