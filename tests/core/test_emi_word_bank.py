"""EMI acceptance for the 59 existing cards, their categories, and private deal output."""

from collections import Counter

from pretend2paint.core.part_b import Role, WordBank, deal_words, is_correct_guess, normalize_guess

CATEGORIES = {
    "Fruit（水果）": 15,
    "Everyday Objects（日常用品）": 15,
    "Animals（動物）": 12,
    "Places（地點）": 10,
    "Vehicles（交通工具）": 7,
}


def test_bundled_emi_bank_contains_only_known_category_hints() -> None:
    bank = WordBank.default()
    assert len(bank) == 59
    assert Counter(card.hint for card in bank.cards) == CATEGORIES
    for card in bank.cards:
        assert card.answer.isascii()
        assert any(any("\u4e00" <= char <= "\u9fff" for char in alias) for alias in card.aliases)
        assert all(is_correct_guess(guess, card) for guess in (card.answer, *card.aliases))
        assert not is_correct_guess(card.hint, card)
        for answer in (card.answer, *card.aliases):
            assert normalize_guess(answer) not in normalize_guess(card.hint)


def test_bundled_emi_deal_sends_only_the_category_to_each_spy() -> None:
    players = ("a", "b", "c", "d")
    for card in WordBank.default().cards:
        for spy in players:
            deals = deal_words(players, spy, card)
            assert set(deals) == set(players)
            for pid, deal in deals.items():
                if pid == spy:
                    assert (deal.role, deal.text) == (Role.SPY, card.hint)
                    assert deal.text in CATEGORIES
                else:
                    assert (deal.role, deal.text) == (Role.CIVILIAN, card.answer)
