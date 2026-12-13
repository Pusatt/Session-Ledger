from datetime import date, datetime, timedelta

from sysrapor.models import Session
from sysrapor.report import DATA_LIMIT_NOTE, RANGES, build_report, text_report

NOW = datetime(2026, 12, 13, 12, 0)


def S(days_ago, minutes, app="A", src="Steam"):
    st = NOW - timedelta(days=days_ago)
    return Session(src, app, st, st + timedelta(minutes=minutes), app)


def test_new_ranges_present():
    ids = [r[0] for r in RANGES]
    assert ids[-2:] == ["1y", "all"]


def test_year_and_all_ranges_monthly():
    data = [S(2, 60), S(40, 30, "B"), S(200, 90), S(500, 45, "C")]
    ry = build_report(data, "1y", NOW)
    assert ry.count == 3 and ry.period == "month"
    assert ry.total_seconds == (60 + 30 + 90) * 60
    assert sum(m.seconds for m in ry.days) == ry.total_seconds
    assert ry.days[0].day == date(2026, 12, 1) and len(ry.days) in (12, 13)
    ra = build_report(data, "all", NOW)
    assert ra.count == 4 and ra.since.date() == (NOW - timedelta(days=500)).date()
    assert ra.earliest == NOW - timedelta(days=500)
    txt = text_report(ra)
    assert "AYLIK KIRILIM" in txt and DATA_LIMIT_NOTE in txt and "GÜNLÜK KIRILIM" not in txt
    # Boş aylar metin raporu uzatmaz
    assert txt.count("kayıt yok") == 0


def test_text_report_session_cap():
    data = [S(i, 30, f"A{i}") for i in range(1, 300)]
    txt = text_report(build_report(data, "1y", NOW))
    assert "(en yeni 100 / 299)" in txt and "199 eski oturum daha var" in txt
    short = text_report(build_report(data, "1m", NOW))
    assert "eski oturum daha var" not in short


def test_all_range_with_empty_archive():
    rep = build_report([], "all", NOW)
    assert rep.count == 0 and "Seçili aralıkta kayıt bulunamadı." in text_report(rep)
