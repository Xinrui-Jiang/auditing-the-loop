"""Offline parts of the tools: WER normalisation and the dialogue status thresholds."""
from auditloop.tools import dialogue_status, normalise_speech, word_error_rate


def test_wer_ignores_case_and_punctuation():
    assert word_error_rate("Grandma, they found me.", "grandma they found me") == 0.0
    assert word_error_rate("He won't help us.", "") == 1.0
    assert 0 < word_error_rate("Doctor! My mistress—she's breech!", "Doctor, my mistress is breech") < 1


def test_dialogue_status_thresholds():
    assert dialogue_status("en", 0.0, "en") == "pass"
    assert dialogue_status("en", 0.25, "en") == "uncertain"  # one word off: the verifier's hearing decides
    assert dialogue_status("en", 0.6, "en") == "fail"
    assert dialogue_status("zh", 0.0, "en") == "fail"  # right words in the wrong language still fail A1


def test_dash_inside_the_line_keeps_two_words():
    # a dash inside the line separates two words
    assert word_error_rate("Doctor! My mistress—she's breech!", "Doctor! My mistress! She's breech!") == 0.0
    assert word_error_rate("What… what is this?", "What? What is this?") == 0.0


def test_normalise_speech():
    assert normalise_speech("What… what is this?") == "what what is this"


def test_estimated_cost_from_price_table():
    from auditloop.generate import estimated_cost
    assert estimated_cost("seedance-2.0", 8, "480p") == 0.538


def test_laughter_is_one_token():
    assert word_error_rate("Ha ha ha! Ha ha!", "Hahaha! Haha!") == 0.0
    assert word_error_rate("Ha ha ha! Ha ha!", "I'm sorry.") >= 1.0


def test_words_split_differently_are_the_same_line():
    assert word_error_rate("Nan Xi, you dare hit me? I'm pregnant!", "Nanxi, you dare hit me? I'm pregnant!") == 0.0



def test_a_name_heard_as_a_similar_word_counts_only_when_the_item_lists_the_name():
    line = "Nan Xi, you dare hit me? I'm pregnant!"
    assert word_error_rate(line, "Nancy, you dare hit me? I'm pregnant!", ["Nan Xi"]) == 0.0
    assert word_error_rate(line, "Nan Shi, you dare hit me? I'm pregnant!", ["Nan Xi"]) == 0.0
    assert word_error_rate(line, "Nancy, you dare hit me? I'm pregnant!") > 0.0  # no name listed: exact words only
    assert word_error_rate(line, "Nancy, you dare kick me? I'm pregnant!", ["Nan Xi"]) > 0.0  # other words stay exact
    assert word_error_rate("Li, wait for me.", "He, wait for me.", ["Li"]) > 0.0  # short names get no tolerance


def test_spoken_forms_count_as_the_same_words():
    line = "I’m just going to live my own life!"
    assert word_error_rate(line, "I'm just gonna live my own life!") == 0.0
    assert word_error_rate("We're sure to win!", "We are sure to win") == 0.0
    assert word_error_rate(line, "I'm just gonna leave my own life!") > 0.0
