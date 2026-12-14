import datetime

import bs4
import pytest

from roster_scraper.services import matchup_week


LEAGUE_URL = "https://hockey.fantasysports.yahoo.com/hockey/101"


def league_page(week=11, mid2=2):
    return bs4.BeautifulSoup(
        f'''<select><option selected value="?matchup_week={week}&module=matchups">Week {week}</option></select>
        <li class="Linkable Listitem No-p" data-target="/hockey/101/matchup?week={week}&mid1=1&mid2={mid2}">
        <div class="Fz-sm Phone-fz-xs Ell"><a href="{LEAGUE_URL}/1">Team 1</a></div>
        <div class="Fz-sm Phone-fz-xs Ell"><a href="{LEAGUE_URL}/{mid2}">Team {mid2}</a></div></li>''',
        "lxml",
    )


def matchup_page(week=11, start=datetime.date(2026, 12, 7), days=7):
    return bs4.BeautifulSoup(
        f'<select><option selected value="?week={week}&mid1=1">Week {week}</option></select>'
        + "".join(
            f'<a href="/hockey/101/matchup?week={week}&date={start + datetime.timedelta(days=i)}">Day</a>'
            for i in range(days)
        ),
        "lxml",
    )


def resolve(pages, current_week=10, today=datetime.date(2026, 11, 30)):
    calls = []

    def fetch(url, proxies, proxy):
        calls.append((url, proxies, proxy))
        return pages[len(calls) - 1], f"proxy-{len(calls)}"

    result, proxy = matchup_week.resolve_next_matchups(
        "101",
        [f"{LEAGUE_URL}/matchup?week={current_week}&mid1=1&mid2=3"],
        ["proxy"],
        "initial",
        parse_full_page=fetch,
        today=today,
    )
    return result, proxy, calls


def test_discovers_different_future_pairings_and_preserves_proxy():
    page = league_page()
    page.append(
        bs4.BeautifulSoup(
            '<select><option selected value="?matchup_week=10&module=standings">Week 10</option></select>',
            "lxml",
        )
    )
    result, proxy, calls = resolve([page, matchup_page()])
    assert result.week == 11
    assert result.team_links == [f"{LEAGUE_URL}/1", f"{LEAGUE_URL}/2"]
    assert "mid2=2" in result.matchup_links[0]
    assert result.start_date == datetime.date(2026, 12, 7)
    assert result.end_date == datetime.date(2026, 12, 13)
    assert calls[0][0] == f"{LEAGUE_URL}?matchup_week=11&module=matchups&lhst=matchups"
    assert calls[1][2] == "proxy-1"
    assert proxy == "proxy-2"


@pytest.mark.parametrize(
    "page", [league_page(10), league_page(mid2=0), bs4.BeautifulSoup("", "lxml")]
)
def test_rejects_current_week_fallback_unpublished_or_bye_pairings(page):
    with pytest.raises(matchup_week.MatchupWeekUnavailable):
        resolve([page])


@pytest.mark.parametrize(
    "page",
    [
        matchup_page(10),
        matchup_page(start=datetime.date(2026, 11, 29)),
        bs4.BeautifulSoup("<p>Dec 7 - 13</p>", "lxml"),
    ],
)
def test_rejects_unverified_week_or_dates(page):
    with pytest.raises(matchup_week.MatchupWeekUnavailable):
        resolve([league_page(), page])


def test_uses_actual_extended_week_dates_across_new_year():
    result, _, _ = resolve(
        [
            league_page(),
            matchup_page(start=datetime.date(2026, 12, 28), days=14),
        ]
    )
    assert result.end_date == datetime.date(2027, 1, 10)


@pytest.mark.parametrize("today", [datetime.date(2026, 12, 13), datetime.date(2026, 12, 14)])
def test_accepts_next_yahoo_week_starting_today_during_monday_rollover(today):
    result, _, _ = resolve(
        [league_page(12), matchup_page(12, start=datetime.date(2026, 12, 14))],
        current_week=11,
        today=today,
    )
    assert result.week == 12
    assert result.start_date == datetime.date(2026, 12, 14)
    assert result.end_date == datetime.date(2026, 12, 20)


def test_rejects_next_yahoo_week_already_started_before_today():
    with pytest.raises(matchup_week.MatchupWeekUnavailable, match="starts on 2026-12-14"):
        resolve(
            [league_page(12), matchup_page(12, start=datetime.date(2026, 12, 14))],
            current_week=11,
            today=datetime.date(2026, 12, 15),
        )


def test_rejects_missing_current_week_without_fetching():
    with pytest.raises(matchup_week.MatchupWeekUnavailable, match="current"):
        matchup_week.resolve_next_matchups(
            "101",
            [],
            [],
            parse_full_page=lambda *a: pytest.fail("Unexpected fetch"),
            today=datetime.date(2026, 11, 30),
        )


def test_date_parser_ignores_other_weeks_and_incomplete_navigation():
    page = matchup_page()
    page.select("a")[3].decompose()
    page.append(bs4.BeautifulSoup('<a href="?week=10&date=2026-12-10">Other week</a>', "lxml"))
    assert matchup_week.matchup_dates(page, 11) is None
