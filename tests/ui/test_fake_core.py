from pretend2paint.ui.fake_core import TOTAL_ROUNDS, FakeCore
from pretend2paint.ui.round_result import round_result_model


def test_preview_shows_what_the_player_typed() -> None:
    right = round_result_model(FakeCore().settle("西瓜"))
    assert (right.spy_guess, right.guess_correct) == ("西瓜", True)
    assert right.title == "間諜被抓到了，但猜中答案！"
    wrong = round_result_model(FakeCore().settle("哈密瓜"))
    assert (wrong.spy_guess, wrong.guess_correct) == ("哈密瓜", False)
    assert wrong.title == "間諜被抓到了！"


def test_preview_last_round_ends_the_game() -> None:
    core = FakeCore()
    core.round_no = TOTAL_ROUNDS
    model = round_result_model(core.settle(None))
    assert model.is_game_over and not model.can_next_round
    assert [rank for rank, _name, _score in model.ranking] == [1, 1, 3, 4]


def test_preview_votes_follow_the_rules() -> None:
    rows = round_result_model(FakeCore().settle("西瓜")).drawings
    marked = [row for row in rows if "參考圖" in row.note]
    assert [row.votes for row in marked] == [0]
    assert sum(row.votes for row in rows) == 3
