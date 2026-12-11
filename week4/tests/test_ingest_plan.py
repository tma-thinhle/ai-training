"""Check occurrence identity planning without database or model stand-ins."""

from dataclasses import replace
from uuid import UUID

import pytest

from week4.ingestion.chunking import chunk_text
from week4.ingestion.update_plan import ExistingChunk, plan_chunk_update


def chunks(*letters):
    return chunk_text("".join(letter + "\n\n" for letter in letters), max_tokens=2)


def existing(*letters):
    return [ExistingChunk(UUID(int=index + 1), "DOC-1", chunk.position,
                          chunk.text, chunk.text_hash)
            for index, chunk in enumerate(chunks(*letters))]


def test_new_document_gets_distinct_occurrence_ids():
    plan = plan_chunk_update("DOC-1", [], chunks("A", "A"))
    assert len(plan.chunks) == 2
    assert len({item.chunk_id for item in plan.chunks}) == 2
    assert all(isinstance(item.chunk_id, UUID) and item.is_new for item in plan.chunks)
    assert plan.removed_ids == ()


def test_unchanged_document_reuses_every_id():
    old = existing("A", "B")
    new = chunks("A", "B")
    plan = plan_chunk_update("DOC-1", old, new)
    assert [item.chunk_id for item in plan.chunks] == [item.chunk_id for item in old]
    assert all(not item.is_new for item in plan.chunks)
    assert [item.chunk for item in plan.chunks] == new
    assert plan.removed_ids == ()


def test_duplicate_move_insert_and_remove_produce_one_consistent_plan():
    old = existing("A", "A", "B", "D")
    new = chunks("A", "B", "A", "C")
    plan = plan_chunk_update("DOC-1", old, new)
    assert [item.chunk_id for item in plan.chunks[:3]] == [UUID(int=i) for i in (1, 3, 2)]
    assert not any(item.is_new for item in plan.chunks[:3])
    assert plan.chunks[3].is_new
    assert plan.chunks[3].chunk_id not in {item.chunk_id for item in old}
    assert plan.removed_ids == (UUID(int=4),)
    assert [item.chunk for item in plan.chunks] == new
    assert len({item.chunk_id for item in plan.chunks}) == 4
    assert plan.doc_id == "DOC-1"


def test_one_old_occurrence_cannot_supply_two_new_ids():
    plan = plan_chunk_update("DOC-1", existing("A"), chunks("A", "A"))
    assert plan.chunks[0].chunk_id == UUID(int=1)
    assert not plan.chunks[0].is_new and plan.chunks[1].is_new
    assert plan.chunks[1].chunk_id != plan.chunks[0].chunk_id


def test_removing_duplicate_keeps_first_copy_and_removes_only_unused_id():
    plan = plan_chunk_update("DOC-1", existing("A", "A"), chunks("A"))
    assert plan.chunks[0].chunk_id == UUID(int=1)
    assert plan.removed_ids == (UUID(int=2),)


def test_database_row_order_does_not_change_duplicate_matching():
    old = existing("A", "A", "B")
    plan = plan_chunk_update("DOC-1", list(reversed(old)), chunks("A", "B", "A"))
    assert [item.chunk_id for item in plan.chunks] == [UUID(int=i) for i in (1, 3, 2)]


def test_reused_occurrence_takes_new_source_range_and_position():
    old = existing("A", "B")
    new = chunks("C", "B", "A")
    plan = plan_chunk_update("DOC-1", old, new)
    moved = plan.chunks[2]
    assert moved.chunk_id == UUID(int=1)
    assert moved.chunk == new[2]
    assert moved.chunk.start_char != 0
    assert old[0].position == 0


def test_changed_text_does_not_reuse_id_just_because_position_matches():
    plan = plan_chunk_update("DOC-1", existing("A"), chunks("B"))
    assert plan.chunks[0].is_new
    assert plan.chunks[0].chunk_id != UUID(int=1)
    assert plan.removed_ids == (UUID(int=1),)


def test_foreign_document_cannot_enter_this_update_plan():
    with pytest.raises(ValueError, match="requested document"):
        plan_chunk_update("OTHER-DOC", existing("A"), chunks("A"))


def test_duplicate_old_id_is_rejected():
    old = existing("A", "B")
    old[1] = replace(old[1], chunk_id=old[0].chunk_id)
    with pytest.raises(ValueError, match="distinct UUIDs"):
        plan_chunk_update("DOC-1", old, chunks("A"))


def test_duplicate_old_position_is_rejected():
    old = existing("A", "B")
    old[1] = replace(old[1], position=0)
    with pytest.raises(ValueError, match="positions"):
        plan_chunk_update("DOC-1", old, chunks("A"))


@pytest.mark.parametrize("which", ["old", "new"])
def test_invalid_text_hash_is_not_allowed_to_reuse_an_embedding(which):
    old, new = existing("A"), chunks("A")
    if which == "old":
        old[0] = replace(old[0], text_hash="wrong")
    else:
        new[0] = replace(new[0], text_hash="wrong")
    with pytest.raises(ValueError, match="hash must match"):
        plan_chunk_update("DOC-1", old, new)


def test_invalid_new_order_is_rejected():
    with pytest.raises(ValueError, match="consecutive positions"):
        plan_chunk_update("DOC-1", [], [replace(chunks("A")[0], position=5)])


def test_empty_input_cannot_silently_plan_document_deletion():
    with pytest.raises(ValueError, match="explicit document delete"):
        plan_chunk_update("DOC-1", existing("A"), [])
