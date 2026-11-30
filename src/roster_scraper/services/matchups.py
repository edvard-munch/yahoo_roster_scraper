from dataclasses import dataclass
import datetime
from collections.abc import Callable
from typing import Any

import bs4
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from . import matchup_week, yahoo_scraper


@dataclass
class MatchupsContext:
    columns: dict[str, tuple[int, int]]
    wide_column_width: int
    number_of_matchups_processed_message: str
    matchup_totals_parameter: str
    matchup_result_classes: str
    team_name_matchup_result_classes: str
    proxies_scraper: Any
    parse_full_page: Callable[..., tuple[bs4.BeautifulSoup, Any]]
    scrape_from_page: Callable[..., list[Any]]
    selection: matchup_week.MatchupSelection | None = None
    projection_start_date: datetime.date | None = None


def process_matchups(
    context: MatchupsContext,
    matchup_links,
    team_totals_dict,
    proxies,
    proxy=None,
) -> Any:
    if context.selection is not None:
        return process_future_matchups(context, matchup_links, team_totals_dict, proxies, proxy)
    number_of_matchups_processed_message = context.number_of_matchups_processed_message
    matchup_totals_parameter = context.matchup_totals_parameter
    matchup_result_classes = context.matchup_result_classes
    team_name_matchup_result_classes = context.team_name_matchup_result_classes
    proxies_scraper = context.proxies_scraper
    parse_full_page = context.parse_full_page
    scrape_from_page = context.scrape_from_page
    headers = []
    row_number = 0
    matchup_rows = [[]]

    if proxies and not proxy:
        proxy = proxies_scraper.get_proxy(proxies)
    elif not proxies:
        proxy = None

    for link_index, link in enumerate(matchup_links):
        soup, proxy = parse_full_page(link + matchup_totals_parameter, proxies, proxy)
        tables = scrape_from_page(soup, "table", "class", matchup_result_classes)

        if not tables:
            print(f"Skipping matchup: result table not found ({link})")
            continue

        table = tables[0]
        thead = table.find("thead")
        tbody = table.find("tbody")

        if not thead or not tbody:
            print(f"Skipping matchup: malformed table structure ({link})")
            continue

        if not headers:
            headers = thead.find_all("th")

            for header in headers:
                matchup_rows[row_number].append(header.string)

            row_number += 1
            matchup_rows.append([])

        rows = tbody.find_all("tr")
        number_of_cells = 0

        for row in rows:
            cells = row.find_all("td")

            if not number_of_cells:
                number_of_cells = len(cells)

            prognosis = {}

            for cell in cells:
                try:
                    name = cell.find("span", class_=team_name_matchup_result_classes).string
                    prognosis = team_totals_dict.get(name, {})

                except AttributeError:
                    name = cell.string

                matchup_rows[row_number].append(name)

            row_values = matchup_rows[row_number][1 : len(prognosis) + 1]
            prognosis_values = list(prognosis.values())

            for value_num, _ in enumerate(row_values):
                try:
                    value = float(row_values[value_num])
                except (ValueError, TypeError):
                    value = 0.0

                row_values[value_num] = value + prognosis_values[value_num]

            matchup_rows[row_number][1 : len(prognosis) + 1] = row_values

            row_number += 1
            matchup_rows.append([])

        print(number_of_matchups_processed_message.format(link_index + 1, len(matchup_links)))
        for _ in range(0, number_of_cells):
            matchup_rows[row_number].append(None)

        row_number += 1
        matchup_rows.append([])

    return matchup_rows, proxy


def process_future_matchups(context, matchup_links, team_totals_dict, proxies, proxy):
    selection = context.selection
    rows = [
        [
            f"Next matchup: Yahoo week {selection.week} | {selection.start_date} to {selection.end_date}"
            f" | Games from {context.projection_start_date or selection.start_date}"
            " | Skater projections only, using current rosters"
        ]
    ]
    headers = None
    for link in matchup_links:
        url = urlsplit(link)
        query = dict(parse_qsl(url.query))
        query["date"] = "totals"
        soup, proxy = context.parse_full_page(
            urlunsplit(url._replace(query=urlencode(query))),
            proxies,
            proxy,
        )
        if matchup_week.selected_week(soup) != selection.week or matchup_week.matchup_dates(
            soup, selection.week
        ) != (selection.start_date, selection.end_date):
            raise matchup_week.MatchupWeekUnavailable(
                "Yahoo returned a different matchup week while building projections."
            )
        tables = context.scrape_from_page(soup, "table", "class", context.matchup_result_classes)
        if not tables or not tables[0].thead or not tables[0].tbody:
            raise matchup_week.MatchupWeekUnavailable(
                "Future matchup stats table is not available yet."
            )
        table = tables[0]
        page_headers = [cell.get_text(strip=True) for cell in table.thead.find_all("th")]
        if not page_headers or (headers is not None and headers != page_headers):
            raise matchup_week.MatchupWeekUnavailable(
                "Future matchup categories could not be verified."
            )
        if headers is None:
            headers = page_headers
            rows.append(headers)
        team_rows = table.tbody.find_all("tr")
        if len(team_rows) != 2:
            raise matchup_week.MatchupWeekUnavailable(
                "Future matchup must contain two known teams."
            )
        for row in team_rows:
            name = row.find("span", class_=context.team_name_matchup_result_classes)
            if name is None:
                raise matchup_week.MatchupWeekUnavailable(
                    "Future matchup team name is unavailable."
                )
            team_name = yahoo_scraper.clean_team_name(name.get_text(strip=True))
            projections = team_totals_dict.get(team_name)
            if projections is None:
                raise matchup_week.MatchupWeekUnavailable(
                    f"No roster projections available for {team_name}."
                )
            # Match by category name, never Yahoo's existing scores or dict order.
            # Unsupported categories (e.g. goalie ratios) stay blank.
            rows.append([team_name, *[projections.get(header, "") for header in headers[1:]]])
        rows.append([])
    return rows, proxy
