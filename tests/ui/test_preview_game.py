import random

from pretend2paint.core.part_b import WordBank
from pretend2paint.ui.preview_game import PreviewGame
from pretend2paint.ui.round_result import round_result_model
from pretend2paint.ui.text_filter import guess_error


def _rounds(count: int):
    """跑很多局，每局回傳 (game, 結果 model)。"""
    for seed in range(count):
        game = PreviewGame(random.Random(seed))
        yield game, round_result_model(game.settle("不可能的答案" if game.must_guess else None))


def test_answer_and_spy_change() -> None:
    games = [game for game, _ in _rounds(200)]
    assert len({game.card.answer for game in games}) > 30
    assert {game.spy_name for game in games} == {"Alice", "Bob", "Charlie", "Dave"}


def test_all_outcomes_appear_and_marked_drawing_has_no_votes() -> None:
    titles = set()
    for game, model in _rounds(400):
        titles.add(model.title)
        notes = {row.note: row for row in model.drawings}
        assert notes["參考圖"].votes == 0
        assert sum(row.votes for row in model.drawings) == len(game.votes) <= 3
        top = max(row.votes for row in model.drawings)
        spy_on_top = notes["間諜"].votes == top
        assert (model.title == "間諜成功潛伏！") == (not spy_on_top)
    assert titles == {"間諜成功潛伏！", "間諜被抓到了！", "平票！間諜沒猜中"}


def test_correct_answer_and_alias_are_accepted_by_core() -> None:
    game = next(g for g, _ in _rounds(50) if g.must_guess and g.card.aliases)
    for guess in (game.card.answer, game.card.aliases[0].upper()):
        assert round_result_model(game.settle(guess)).guess_correct is True


def test_spy_hint_never_contains_the_answer() -> None:
    for game, _ in _rounds(100):
        assert game.guess_view().my_text == game.card.hint
        assert game.card.answer not in game.card.hint


def test_game_ends_after_core_rounds() -> None:
    game = PreviewGame(random.Random(1))
    for _ in range(4):
        assert round_result_model(game.settle(None)).can_next_round
        game.start_round()
    model = round_result_model(game.settle(None))
    assert model.is_game_over and not model.can_next_round
    assert len(model.ranking) == 4
    totals = {row.name: row.total for row in model.scores}
    assert {name: score for _rank, name, score in model.ranking} == totals


def test_every_word_bank_answer_passes_the_text_filter() -> None:
    for card in WordBank.default().cards:
        for text in (card.answer, *card.aliases):
            assert guess_error(text) is None
