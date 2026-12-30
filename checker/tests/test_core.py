import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from dari_variety_checker import check_text, score_opportunities, Lexicon, Entry, tokenize, tokenize_joined, normalize_chars, spec_hash
from dari_variety_checker import codepoints
from dari_variety_checker.calendar_markers import (
    gregorian_to_solar, solar_to_gregorian, dates_agree, find_months)
from dari_variety_checker.normalize import stems, nisba_stems


def E(i, concept, subtype, af, ir, a="strong", r="strong", trig=None, locked=None, scored=True):
    return Entry(i, concept, "test", subtype, af, ir, afghan_strength=a, iranian_strength=r, en_triggers=trig or [],
                 locked=locked or {}, scored=scored)


LEX = Lexicon([
    E("t.hospital", "hospital", "V-LEX", ["شفاخانه"], ["بیمارستان"], trig=[r"\bhospitals?\b"]),
    E("t.university", "university", "V-LEX", ["پوهنتون"], ["دانشگاه"], r="weak"),
    E("t.korea_s", "South Korea", "V-NE", ["کوریای جنوبی"], ["کرهٔ جنوبی"]),
    E("t.japan", "Japan", "V-NE", ["جاپان"], ["ژاپن"], trig=[r"(?-i:\bJapan(ese)?\b)"]),
    E("t.doctor", "doctor", "V-LEX", ["داکتر"], ["پزشک"]),
    E("t.governor", "governor", "V-TERM", ["والی"], ["استاندار"]),
    E("t.pm", "prime minister", "V-TERM", ["صدراعظم"], ["نخست‌وزیر"]),
    E("t.province", "province", "V-TERM", ["ولایت"], ["استان"]),
    E("t.un", "United Nations", "V-NE", ["ملل متحد"], ["سازمان ملل"], trig=[r"(?-i:\bUnited Nations\b|\bUN\b)"]),
    E("t.midwife", "midwife", "V-LEX", ["قابله"], ["ماما"]),
    E("t.uncle", "maternal uncle", "V-LEX", ["ماما"], ["دایی"]),
    E("t.cold", "common cold", "V-LEX", ["زکام", "ریزش"], ["سرماخوردگی"], locked={"afghan": ["ریزش"]}),
    E("t.america", "America", "V-NE", ["امریکا"], ["آمریکا"], a="weak", r="weak",
      trig=[r"(?-i:\bAmericans?\b|\bAmerica\b|\bUnited States\b|\bU\.S\.|\bUS\b)"]),
    E("month.gregorian.01", "January", "V-CAL", ["جنوری"], ["ژانویه"], trig=[r"(?-i:\bJanuary\b)"]),
    E("month.gregorian.03", "March", "V-CAL", ["مارچ"], ["مارس"], trig=[r"(?-i:\bMarch\b)"]),
    E("month.solar.04", "Solar Hijri month 4", "V-CAL", ["سرطان"], ["تیر"]),
    E("month.solar.07", "Solar Hijri month 7", "V-CAL", ["میزان"], ["مهر"]),
    E("month.solar.09", "Solar Hijri month 9", "V-CAL", ["قوس"], ["آذر"]),
    E("month.solar.10", "Solar Hijri month 10", "V-CAL", ["جدی"], ["دی"]),
    E("month.solar.01", "Solar Hijri month 1", "V-CAL", ["حمل"], ["فروردین"]),
], shared_phrases=[{"form": "سازمان ملل متحد", "reason": "shared full name"}, {"form": "ولایت فقیه", "reason": "Iranian term"}])


def toks(s):
    return [t for t, _, _ in tokenize(s)]


def label(s):
    return check_text(s, LEX).label


# ---------------------------------------------------------------- normalization
def test_arabic_letters_fold_for_matching_only():
    raw = "كي"  # Arabic kaf + Arabic yeh
    assert normalize_chars(raw) == "کی"
    a = codepoints.audit(raw)
    assert a["arabic_kaf_0643"] == 1 and a["arabic_yeh_064A"] == 1


def test_zwnj_ends_a_token_and_is_remembered():
    assert toks("شفاخانه‌ها") == ["شفاخانه", "ها"]
    t, j = tokenize_joined("شفاخانه‌ها در شهر")
    assert t == ["شفاخانه", "ها", "در", "شهر"] and j == [False, True, False, False]


def test_ezafe_hamza_dropped():
    assert toks("کرهٔ جنوبی") == ["کره", "جنوبی"]
    assert toks("سنبلهٔ") == ["سنبله"]


def test_digits_fold():
    assert toks("۱۴۰۳") == ["1403"] and toks("١٤٠٣") == ["1403"]


def test_hamza_on_alef_folds_and_hamza_on_waw_does_not():
    assert toks("هیأت") == toks("هیات")
    assert toks("مسؤول") != toks("مسوول") and toks("مسئول") != toks("مسوول")


def test_invisible_marks_do_not_split_a_word():
    assert toks("شفا\u061cخانه") == ["شفاخانه"]
    assert toks("شفا\u00adخانه") == ["شفاخانه"]


def test_presentation_forms_are_mapped():
    assert toks("\ufeb7\ufed4\ufe8e\ufea7\ufe8e\ufee7\ufeea") == ["شفاخانه"]


def test_only_the_ha_plural_is_removed():
    assert "بیمارستان" in stems("بیمارستانهای")
    assert stems("پزشکی") == ["پزشکی"]          # "medical" is not "physician"
    assert stems("های") == ["های"]
    assert "جاپان" in nisba_stems("جاپانی") and "امریکا" in nisba_stems("امریکایی")


# ---------------------------------------------------------------- labels
def test_labels():
    assert label("او به شفاخانه رفت.") == "afghan-marked"
    assert label("او به بیمارستان رفت.") == "iranian-marked"
    assert label("از شفاخانه به بیمارستان رفت.") == "mixed"
    assert label("او به خانه رفت.") == "unmarked"


def test_weak_forms_never_decide():
    r = check_text("او در دانشگاه درس می‌خواند.", LEX)
    assert r.label == "unmarked" and r.counts["iranian_weak"] == 1
    assert label("او در پوهنتون درس می‌خواند.") == "afghan-marked"
    assert label("رئیس‌جمهور امریکا گفت.") == "unmarked"


def test_joined_and_zwnj_plurals_match():
    assert label("بیمارستانها پر شده‌اند.") == "iranian-marked"
    assert label("بیمارستان‌های شهر") == "iranian-marked"
    assert label("شفاخانه‌های شهر") == "afghan-marked"


def test_multiword_with_ezafe_variants():
    for s in ["کرهٔ جنوبی", "کره جنوبی", "کره‌ی جنوبی", "کره ی جنوبی"]:
        assert label(s) == "iranian-marked", s
    assert label("کوریای جنوبی") == "afghan-marked"


def test_relational_ending_on_names_only():
    assert label("شرکت جاپانی") == "afghan-marked"
    assert label("شرکت ژاپنی") == "iranian-marked"
    assert label("خدمات پزشکی") == "unmarked"      # the adjective is another word


def test_half_of_a_compound_is_not_matched():
    assert label("آقای والی‌زاده گفت.") == "unmarked"      # a surname, not "governor"
    assert label("والی هرات گفت.") == "afghan-marked"
    assert label("نخست‌وزیر گفت.") == "iranian-marked" and label("نخست وزیر گفت.") == "iranian-marked"


def test_shared_phrase_is_matched_first():
    assert label("سازمان ملل متحد اعلام کرد.") == "unmarked"
    assert label("سازمان ملل اعلام کرد.") == "iranian-marked"
    assert label("اصل ولایت فقیه") == "unmarked"
    assert label("ولایت هرات") == "afghan-marked"


def test_form_listed_for_both_standards_never_counts():
    r = check_text("ماما آمد.", LEX)
    assert r.label == "unmarked" and any(f.kind == "shared" for f in r.flags)


def test_locked_form_never_counts():
    r = check_text("ریزش کوه راه را بست.", LEX)
    assert r.label == "unmarked" and r.counts["afghan_weak"] == 1
    assert label("زکام دارد.") == "afghan-marked"


def test_arabic_codepoints_do_not_hide_a_marker_and_are_reported():
    r = check_text("بيمارستان", LEX)  # typed with Arabic yeh
    assert r.label == "iranian-marked"
    assert any(f.code == "ORTH-YEH" for f in r.flags)


# ---------------------------------------------------------------- calendar
def test_month_needs_date_context_when_ambiguous():
    assert label("او به سرطان مبتلا شد.") == "unmarked"
    assert label("میزان بارندگی کم بود.") == "unmarked"
    assert label("در ۱۵ سرطان ۱۴۰۳ امضا شد.") == "afghan-marked"
    assert label("در ۱۵ تیر ۱۴۰۳ امضا شد.") == "iranian-marked"
    assert label("در ماه میزان آغاز می‌شود.") == "afghan-marked"
    assert label("او با تیر زخمی شد.") == "unmarked"


def test_phrases_that_are_not_dates():
    assert label("رقم اول میزان مقاومت را نشان می‌دهد.") == "unmarked"
    assert label("به میزان ۱۵۰۰ تن رسید.") == "unmarked"
    assert label("به میزان ۱۴۰۰ تن رسید.") == "unmarked"
    assert label("میزان سال گذشته بیشتر بود.") == "unmarked"
    assert label("متولدان برج سرطان") == "unmarked"       # the sign of the zodiac
    assert label("سه ماه می‌شود که نیامده است.") == "unmarked"


def test_ordinal_days_and_joined_month_word():
    assert label("ششم جدی سالروز است.") == "afghan-marked"
    assert label("دوم دی برگزار شد.") == "iranian-marked"
    assert label("در آذرماه برگزار شد.") == "iranian-marked"
    assert label("۱۵ برج حمل") == "afghan-marked"
    assert label("حمل سال ۱۴۰۴") == "afghan-marked"


def test_unambiguous_months_count_alone():
    assert label("در فروردین برگزار شد.") == "iranian-marked"
    assert label("در جنوری برگزار شد.") == "afghan-marked"
    assert label("در ژانویه برگزار شد.") == "iranian-marked"


def test_verbal_prefix_mi_is_not_may():
    assert label("او هر روز می‌رود و می نویسد.") == "unmarked"
    r = check_text("در ۵ می ۲۰۲۴", LEX)
    assert r.label == "unmarked"          # «می» is used by both audiences
    assert any(f.subtype == "V-CAL" and f.strength == "info" for f in r.flags)


def test_solar_hijri_known_dates():
    assert gregorian_to_solar(2024, 3, 20) == (1403, 1, 1)
    assert gregorian_to_solar(2025, 3, 21) == (1404, 1, 1)
    assert gregorian_to_solar(2021, 8, 15) == (1400, 5, 24)
    assert gregorian_to_solar(1979, 2, 11) == (1357, 11, 22)
    assert solar_to_gregorian(1403, 1, 1) == (2024, 3, 20)
    assert solar_to_gregorian(1400, 5, 24) == (2021, 8, 15)


def test_solar_hijri_round_trip():
    import datetime
    d = datetime.date(1990, 1, 1)
    while d < datetime.date(2035, 1, 1):
        s = gregorian_to_solar(d.year, d.month, d.day)
        assert solar_to_gregorian(*s) == (d.year, d.month, d.day)
        d += datetime.timedelta(days=37)


def test_dates_agree_tolerance():
    assert dates_agree((2021, 8, 15), (1400, 5, 24))
    assert dates_agree((2021, 8, 15), (1400, 5, 25))
    assert not dates_agree((2021, 8, 15), (1400, 5, 27))


# ---------------------------------------------------------------- opportunities and triggers
def test_opportunity_scoring():
    out = score_opportunities("The hospital in Japan opened in January.", "شفاخانه در ژاپن در جنوری باز شد.", LEX)
    d = {o["entry"]: o["outcome"] for o in out}
    assert d == {"t.hospital": "afghan", "t.japan": "iranian", "month.gregorian.01": "afghan"}
    out = score_opportunities("The hospital closed.", "مرکز صحی بسته شد.", LEX)
    assert out[0]["outcome"] == "neither"
    out = score_opportunities("Hospitals and one more hospital.", "شفاخانه و بیمارستان", LEX)
    assert out[0]["outcome"] == "both"
    out = score_opportunities("Japanese firms", "شرکت‌های جاپانی", LEX)
    assert out[0]["outcome"] == "afghan"


def test_triggers_do_not_fire_on_other_words():
    def fired(s):
        return sorted(e.id for e in LEX.opportunities(s))
    assert fired("Tell us what you saw.") == []
    assert fired("The US said so.") == ["t.america"] and fired("the U.S. economy") == ["t.america"]
    assert fired("They march every year.") == [] and fired("In March 2020") == ["month.gregorian.03"]
    assert fired("Kim Jong Un spoke.") == [] and fired("The UN said") == ["t.un"]
    assert fired("japan lacquer") == []


def test_released_lexicon_triggers_are_safe():
    lex = Lexicon.load()
    bad = []
    for text in ("tell us about it", "you may go", "they march on", "in general terms", "a roast turkey", "fine china", "nail polish"):
        hit = [e.id for e in lex.opportunities(text)]
        if hit:
            bad.append((text, hit))
    assert not bad, bad


def test_released_lexicon_has_no_function_word_form():
    lex = Lexicon.load()
    for w in ("در", "از", "به", "که", "را"):
        assert (w,) not in lex.forms, w


def test_spec_hash_is_stable_string():
    h = spec_hash()
    assert len(h) == 16 and h == spec_hash()
