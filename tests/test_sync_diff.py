"""Unit and Hypothesis property-based tests for the sync diff engine."""

from dataclasses import replace

from conftest import sample_snapshot
from hypothesis import given
from hypothesis import strategies as st

from uvv_cli.features.sync.core import compute_diffs
from uvv_cli.kernel.ids import MessageId, MoodleEventId
from uvv_cli.kernel.moodle import DeadlineState
from uvv_cli.kernel.portal import BillStatus, MessageSummary, ReadState
from uvv_cli.kernel.sync import DiffCategory, DiffSeverity


def test_identical_snapshots_produce_zero_diffs() -> None:
    snap = sample_snapshot()
    assert compute_diffs(snap, snap) == ()


def test_detects_grade_absence_message_finance_and_moodle_changes() -> None:
    prev = sample_snapshot()

    updated_grade = replace(prev.portal.grades[0], final_grade="9,20", absences="4")
    new_msg = MessageSummary(
        message_id=MessageId("MSG_NEW"),
        title="Novo Aviso",
        date_label="20 dez",
        read_state=ReadState.UNREAD,
    )
    updated_bill = replace(
        prev.portal.finance[0],
        status_label="Em aberto",
        status=BillStatus.OPEN,
    )
    assert prev.moodle is not None
    overdue_event = replace(prev.moodle.events[0], deadline_state=DeadlineState.OVERDUE)
    new_event = replace(
        prev.moodle.events[0],
        event_id=MoodleEventId(501),
        name="Prova Online 2",
    )

    curr = replace(
        prev,
        portal=replace(
            prev.portal,
            grades=(updated_grade,),
            messages=(*prev.portal.messages, new_msg),
            finance=(updated_bill,),
        ),
        moodle=replace(
            prev.moodle,
            events=(overdue_event, new_event),
        ),
    )

    diffs = compute_diffs(prev, curr)
    categories = {d.category for d in diffs}
    assert DiffCategory.GRADE in categories
    assert DiffCategory.ABSENCE in categories
    assert DiffCategory.MESSAGE in categories
    assert DiffCategory.FINANCE in categories
    assert DiffCategory.MOODLE_EVENT in categories
    assert any(d.severity is DiffSeverity.HIGH for d in diffs)


@given(
    new_grade=st.text(min_size=1, max_size=8).filter(lambda s: s != "8,50"),
    new_msg_id=st.text(min_size=1, max_size=12).filter(lambda s: s != "MSG1"),
)
def test_diff_always_reports_grade_and_message_mutations(new_grade: str, new_msg_id: str) -> None:
    prev = sample_snapshot()
    curr = replace(
        prev,
        portal=replace(
            prev.portal,
            grades=(replace(prev.portal.grades[0], final_grade=new_grade),),
            messages=(
                *prev.portal.messages,
                MessageSummary(
                    message_id=MessageId(new_msg_id),
                    title="Auto",
                    date_label="hoje",
                    read_state=ReadState.UNREAD,
                ),
            ),
        ),
    )
    diffs = compute_diffs(prev, curr)
    cats = [d.category for d in diffs]
    assert DiffCategory.GRADE in cats
    assert DiffCategory.MESSAGE in cats
