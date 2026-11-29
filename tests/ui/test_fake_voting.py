from pretend2paint.ui.fake_voting import GALLERY, OWN_LABEL, SAFE_LABEL, FakeVotingCore
from pretend2paint.ui.voting import ABSTAINED_MESSAGE, REVEAL_MESSAGE, voting_model


def test_reveal_shows_the_gallery_without_voting() -> None:
    model = voting_model(FakeVotingCore().reveal_view())

    assert model.show_gallery
    assert not model.can_vote
    assert model.message == REVEAL_MESSAGE
    assert [item.label for item in model.items] == [item.label for item in GALLERY]


def test_voting_excludes_own_and_marked_drawings() -> None:
    model = voting_model(FakeVotingCore().voting_view())

    assert model.can_vote
    selectable = {item.label for item in model.items if item.selectable}
    assert OWN_LABEL not in selectable
    assert SAFE_LABEL not in selectable
    assert selectable == {item.label for item in GALLERY} - {OWN_LABEL, SAFE_LABEL}


def test_vote_locks_the_screen() -> None:
    core = FakeVotingCore()
    model = voting_model(core.vote("D3"))

    assert not model.can_vote
    assert not model.can_submit
    assert model.items[2].label == "D3"


def test_abstain_locks_the_screen() -> None:
    core = FakeVotingCore()
    model = voting_model(core.abstain())

    assert not model.can_vote
    assert not model.can_abstain
    assert model.message == ABSTAINED_MESSAGE
    assert model.selected is None
