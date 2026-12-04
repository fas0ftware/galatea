"""Galatea 0.8: today's lessons from the study plan in her answers."""
import os
from datetime import date

from galatea import chat, study

PLAN = """// Ders planı
# Hafta 1 · 2026-12-07 · Faz A · temeller
! Terminalde rahatça dolaşıyorum
2026-12-07 Pzt
Yazılım 90 | Bilgisayar nasıl çalışır (1/2) | Yazilim/01-bilgisayar-nasil-calisir.md
Matematik 60 | Temel kavramlar (1/4)
2026-12-08 Sal
Türkçe 40 | Sözcükte anlam (1/4)
bu satır anlaşılmıyor
Yazılım 0 | sıfır dakika olmaz
2026-12-13 Paz
Tekrar 45 | Haftalık tekrar
# Hafta 2 · 2026-12-14 · Faz A
2026-12-14 Pzt
Yazılım 90 | Terminal (1/4)
"""


def test_parse():
    p = study.parse(PLAN)
    assert [(w.no, w.start, w.title) for w in p.weeks] == [(1, date(2026, 12, 7), "Faz A · temeller"), (2, date(2026, 12, 14), "Faz A")]
    assert p.weeks[0].goals == ["Terminalde rahatça dolaşıyorum"]
    assert p.days[date(2026, 12, 7)] == [("Yazılım", 90, "Bilgisayar nasıl çalışır (1/2)"), ("Matematik", 60, "Temel kavramlar (1/4)")]
    assert p.days[date(2026, 12, 8)] == [("Türkçe", 40, "Sözcükte anlam (1/4)")]
    assert p.week_of(date(2026, 12, 10)).no == 1 and p.week_of(date(2026, 12, 21)) is None


def test_lines_today_tomorrow_before_after():
    p = study.parse(PLAN)
    out = study.lines(p, date(2026, 12, 7))
    assert out[0] == "study plan: week 1 (Faz A · temeller)" and "- goal: Terminalde rahatça dolaşıyorum" in out
    assert "study today (150 min in all):" in out and "- Yazılım 90 min: Bilgisayar nasıl çalışır (1/2)" in out
    assert "study tomorrow (40 min in all):" in out
    assert "study tomorrow: no lessons" in study.lines(p, date(2026, 12, 8))
    before = study.lines(p, date(2026, 12, 5))
    assert before[0] == "study plan starts on 2026-12-07; first day:" and "- Matematik 60 min: Temel kavramlar (1/4)" in before
    assert study.lines(p, date(2027, 1, 1)) == ["study plan: finished on 2026-12-14"]
    assert study.lines(study.parse(""), date(2026, 12, 7)) == []


def test_reads_the_file_again_only_when_it_changes(tmp_path):
    f = tmp_path / "study.txt"
    s = study.Study(f, today=lambda: date(2026, 12, 7))
    assert s() == [], "no plan yet: nothing to say"
    f.write_text(PLAN, encoding="utf-8")
    assert "study today (150 min in all):" in s()
    f.write_text(PLAN.replace("Matematik 60", "Matematik 30"), encoding="utf-8")
    os.utime(f, (1, 1))
    assert "study today (120 min in all):" in s()
    f.unlink()
    assert s() == []


def test_default_path_follows_xdg(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert study.default_path() == tmp_path / "iris" / "study.txt"


def test_the_plan_goes_into_the_status():
    p = study.parse(PLAN)
    text = chat.status_text({"agents": []}, [], "tr", extra=study.lines(p, date(2026, 12, 7)))
    assert "study today (150 min in all):" in text
    assert '"study"' in chat.SYSTEM["tr"] and '"study"' in chat.SYSTEM["en"]
