from __future__ import annotations

from quej.capture.pipeline import area_from_address
from quej.places.match import Candidate, choose, name_similarity, to_jamo


def cand(name: str, address: str = "서울 성동구 성수동2가 1", sid: str = "1") -> Candidate:
    return Candidate("kakao", sid, name, address, None, "음식점 > 술집", 37.5, 127.0)


def test_jamo_split():
    assert to_jamo("성수") == "ㅅㅓㅇㅅㅜ"


def test_spacing_and_branch_suffixes_still_match():
    assert name_similarity("성수바이닐", "성수 바이닐") == 1.0
    assert name_similarity("바이닐앤플라스틱", "바이닐앤플라스틱 성수점") >= 0.85
    assert name_similarity("바이닐", "커피한잔") < 0.5


def test_choose_is_confident_only_with_a_clear_winner():
    r = choose([cand("성수 바이닐", sid="1"), cand("을지로 커피", sid="2")], "성수바이닐", None, "성수", None)
    assert r.confident and r.best and r.best.source_id == "1"
    tie = choose([cand("바이닐 성수점", sid="1"), cand("바이닐 연남점", sid="2")], "바이닐", None, None, None)
    assert not tie.confident and tie.best is None and len(tie.candidates) == 2


def test_area_from_address():
    assert area_from_address("서울 성동구 성수동2가 277-17") == "성수동"
    assert area_from_address(None, "서울 마포구 와우산로 1") is None
    assert area_from_address("서울 용산구 한남대로 1") == "한남"
