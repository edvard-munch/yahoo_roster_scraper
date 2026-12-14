"""Discover future pairings from Yahoo's week-specific league module."""

import datetime
from dataclasses import dataclass
from urllib.parse import parse_qs, urlencode, urlsplit

from . import yahoo_scraper


class MatchupWeekUnavailable(ValueError):
    """Yahoo did not provide a verifiable future matchup week."""


@dataclass(frozen=True)
class MatchupSelection:
    week: int
    start_date: datetime.date
    end_date: datetime.date
    matchup_links: list[str]
    team_links: list[str]


def selected_week(soup, parameter="week"):
    weeks = set()
    for option in soup.select("option[selected]"):
        query = parse_qs(urlsplit(option.get("value", "")).query)
        if parameter == "matchup_week" and query.get("module") != ["matchups"]:
            continue
        value = query.get(parameter, [])
        if len(value) == 1 and value[0].isascii() and value[0].isdigit():
            weeks.add(int(value[0]))
    return next(iter(weeks)) if len(weeks) == 1 else None


def matchup_dates(soup, week):
    """Read ISO dates only from the requested week's daily matchup navigation.

    This avoids mistaking another week's dropdown text or a news date for the
    selected range, and preserves the years across December/January.
    """
    dates = set()
    for link in soup.select("a[href]"):
        url = urlsplit(link["href"])
        query = parse_qs(url.query)
        if url.path and not url.path.endswith("/matchup"):
            continue
        if query.get("week") != [str(week)]:
            continue
        for value in query.get("date", []):
            try:
                date = datetime.date.fromisoformat(value)
            except ValueError:
                continue
            if date.isoformat() == value:
                dates.add(date)
    if len(dates) < 2:
        return None
    start, end = min(dates), max(dates)
    if (end - start).days + 1 != len(dates):
        return None
    return start, end


def resolve_next_matchups(league_id, current_links, proxies, proxy=None, *, parse_full_page, today):
    weeks = {yahoo_scraper.extract_matchup_week(link) for link in current_links}
    if len(weeks) != 1 or None in weeks:
        raise MatchupWeekUnavailable("Cannot identify the current Yahoo matchup week.")
    week = weeks.pop() + 1
    league_url = yahoo_scraper.BASE_FANTASY_URL + league_id
    query = urlencode({"matchup_week": week, "module": "matchups", "lhst": "matchups"})
    soup, proxy = parse_full_page(f"{league_url}?{query}", proxies, proxy)
    links, teams = yahoo_scraper.get_links(soup, league_url)
    if (
        selected_week(soup, "matchup_week") != week
        or not links
        or any(yahoo_scraper.extract_matchup_week(link) != week for link in links)
        or len(teams) != 2 * len(links)
    ):
        raise MatchupWeekUnavailable(f"Yahoo has not published complete pairings for week {week}.")

    team_ids = []
    for link in links:
        values = parse_qs(urlsplit(link).query)
        pair = [values.get(key, [""])[0] for key in ("mid1", "mid2")]
        if any(not value.isascii() or not value.isdigit() or int(value) < 1 for value in pair):
            raise MatchupWeekUnavailable(f"Yahoo pairings for week {week} are not available yet.")
        team_ids.extend(pair)
    if len(set(team_ids)) != len(team_ids):
        raise MatchupWeekUnavailable(f"Yahoo returned duplicate pairings for week {week}.")

    matchup_soup, proxy = parse_full_page(links[0], proxies, proxy)
    date_range = matchup_dates(matchup_soup, week)
    if selected_week(matchup_soup) != week or not date_range:
        raise MatchupWeekUnavailable(f"Cannot verify the future date range for Yahoo week {week}.")
    # Yahoo can still show the previous matchup during Monday's rollover.
    # Its next week may start today, while all week and date checks still hold.
    if date_range[0] < today:
        raise MatchupWeekUnavailable(
            f"Yahoo week {week} starts on {date_range[0]}, before today ({today}). "
            "Yahoo may still be showing an older current matchup; retry after it updates."
        )
    return MatchupSelection(week, *date_range, links, teams), proxy
