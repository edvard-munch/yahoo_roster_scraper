import bs4
import datetime
import pytest

from roster_scraper import cli, runtime
from roster_scraper.services import yahoo_scraper


def test_main_retries_invalid_proxy_and_league_then_runs_txt(monkeypatch):
    validate_results = iter(
        [cli.SEASON_CHOICES["in_season"], None, "n", None, cli.FORMAT_CHOICES["txt"]]
    )
    inputs = iter(["bad-league", "empty-league", "good-league"])
    links_results = iter(
        [
            ([], []),
            ([], []),
            (["https://example.com/matchup/1"], ["/team/1"]),
        ]
    )
    process_calls = []
    opened_files = []

    monkeypatch.setattr(cli, "validate_input", lambda *args, **kwargs: next(validate_results))
    monkeypatch.setattr("builtins.input", lambda *args, **kwargs: next(inputs))
    monkeypatch.setattr(
        yahoo_scraper,
        "parse_full_page",
        lambda *args, **kwargs: (bs4.BeautifulSoup("<html></html>", "lxml"), None),
    )
    monkeypatch.setattr(yahoo_scraper, "get_links", lambda *args, **kwargs: next(links_results))
    monkeypatch.setattr(runtime, "build_roster_context", lambda *args, **kwargs: "context")
    monkeypatch.setattr(
        runtime.roster_workflow,
        "process_links",
        lambda *args, **kwargs: process_calls.append((args, kwargs)),
    )
    monkeypatch.setattr(
        cli.core_output, "open_file", lambda filename: opened_files.append(filename)
    )

    cli.main()

    assert len(process_calls) == 1
    args, _ = process_calls[0]
    assert args[0] == "context"
    assert args[1] == ["/team/1"]
    assert args[2] == []
    assert args[3] == cli.FORMAT_CHOICES["txt"]
    assert args[4] == yahoo_scraper.RESEARCH_STATS_PAGE
    assert opened_files == [cli.TXT_FILENAME]


def test_main_uses_standings_links_for_json_when_playoffs_header_present(monkeypatch):
    validate_results = iter([cli.SEASON_CHOICES["in_season"], "n", cli.FORMAT_CHOICES["json"]])
    inputs = iter(["19715"])
    process_calls = []
    opened_files = []

    playoffs_soup = bs4.BeautifulSoup(
        f"<html><body>{yahoo_scraper.PLAYOFFS_HEADER}</body></html>", "lxml"
    )

    monkeypatch.setattr(cli, "validate_input", lambda *args, **kwargs: next(validate_results))
    monkeypatch.setattr("builtins.input", lambda *args, **kwargs: next(inputs))
    monkeypatch.setattr(
        yahoo_scraper, "parse_full_page", lambda *args, **kwargs: (playoffs_soup, None)
    )
    monkeypatch.setattr(
        yahoo_scraper,
        "get_links",
        lambda *args, **kwargs: (["https://example.com/matchup/1"], ["/team/1"]),
    )
    monkeypatch.setattr(
        yahoo_scraper,
        "get_links_from_standings",
        lambda league_id, proxies, proxy=None: (["/standing/1", "/standing/2"], proxy),
    )
    monkeypatch.setattr(runtime, "build_roster_context", lambda *args, **kwargs: "context")
    monkeypatch.setattr(
        runtime.roster_workflow,
        "process_links",
        lambda *args, **kwargs: process_calls.append((args, kwargs)),
    )
    monkeypatch.setattr(
        cli.core_output, "open_file", lambda filename: opened_files.append(filename)
    )

    cli.main()

    assert len(process_calls) == 1
    args, _ = process_calls[0]
    assert args[1] == ["/standing/1", "/standing/2"]
    assert args[3] == cli.FORMAT_CHOICES["json"]
    assert opened_files == [cli.POSITIONS_FILENAME]


def test_main_uses_standings_for_preseason_without_matchups(monkeypatch, capsys):
    validate_results = iter([cli.SEASON_CHOICES["preseason"], "n", cli.FORMAT_CHOICES["txt"]])
    inputs = iter(["12922"])
    process_calls = []
    opened_files = []

    monkeypatch.setattr(cli, "validate_input", lambda *args, **kwargs: next(validate_results))
    monkeypatch.setattr("builtins.input", lambda *args, **kwargs: next(inputs))
    monkeypatch.setattr(
        yahoo_scraper,
        "parse_full_page",
        lambda *args, **kwargs: (bs4.BeautifulSoup("<html></html>", "lxml"), None),
    )
    monkeypatch.setattr(yahoo_scraper, "get_links", lambda *args, **kwargs: ([], []))
    monkeypatch.setattr(
        yahoo_scraper,
        "get_team_links_from_league",
        lambda *args, **kwargs: [("/league/1", "League Team")],
    )
    monkeypatch.setattr(
        yahoo_scraper,
        "get_links_from_standings",
        lambda league_id, proxies, proxy=None: (["/standing/1", "/standing/2"], proxy),
    )
    monkeypatch.setattr(
        yahoo_scraper,
        "inspect_team_link",
        lambda link, proxies, proxy=None: (f"Team {link}", proxy),
    )
    monkeypatch.setattr(runtime, "build_roster_context", lambda *args, **kwargs: "context")
    monkeypatch.setattr(
        runtime.roster_workflow,
        "process_links",
        lambda *args, **kwargs: process_calls.append((args, kwargs)),
    )
    monkeypatch.setattr(
        cli.core_output, "open_file", lambda filename: opened_files.append(filename)
    )

    cli.main()

    assert len(process_calls) == 1
    args, _ = process_calls[0]
    assert args[1] == ["/league/1", "/standing/1", "/standing/2"]
    assert args[3] == cli.FORMAT_CHOICES["txt"]
    assert yahoo_scraper.NO_MATCHUPS_FOUND_MESSAGE in capsys.readouterr().out
    assert opened_files == [cli.TXT_FILENAME]


def test_main_runs_google_mode_without_opening_local_file(monkeypatch):
    validate_results = iter(
        [cli.SEASON_CHOICES["in_season"], "n", cli.FORMAT_CHOICES["google_sheets"]]
    )
    inputs = iter(["19715"])
    process_calls = []
    opened_files = []

    monkeypatch.setattr(cli, "validate_input", lambda *args, **kwargs: next(validate_results))
    monkeypatch.setattr("builtins.input", lambda *args, **kwargs: next(inputs))
    monkeypatch.setattr(
        yahoo_scraper,
        "parse_full_page",
        lambda *args, **kwargs: (bs4.BeautifulSoup("<html></html>", "lxml"), None),
    )
    monkeypatch.setattr(
        yahoo_scraper,
        "get_links",
        lambda *args, **kwargs: (["https://example.com/matchup/1"], ["/team/1"]),
    )
    monkeypatch.setattr(runtime, "build_roster_context", lambda *args, **kwargs: "context")
    monkeypatch.setattr(
        runtime.roster_workflow,
        "process_links",
        lambda *args, **kwargs: process_calls.append((args, kwargs)),
    )
    monkeypatch.setattr(
        cli.core_output, "open_file", lambda filename: opened_files.append(filename)
    )

    cli.main()

    assert len(process_calls) == 1
    args, _ = process_calls[0]
    assert args[3] == cli.FORMAT_CHOICES["google_sheets"]
    assert opened_files == []


def test_main_xlsx_uses_season_start_avg_stats_when_enabled(monkeypatch):
    validate_results = iter(
        [
            cli.SEASON_CHOICES["just_started"],
            "n",
            cli.FORMAT_CHOICES["xlsx"],
            cli.FULL_STATS_OUTPUT_CHOICES["xlsx"],
        ]
    )
    inputs = iter(["19715", "", ""])
    process_calls = []
    opened_files = []

    workbook = type(
        "WorkbookSpy",
        (),
        {
            "__init__": lambda self, filename: setattr(self, "filename", filename),
            "add_worksheet": lambda self, name: type("WorksheetSpy", (), {"name": name})(),
            "close": lambda self: None,
        },
    )

    monkeypatch.setattr(cli, "validate_input", lambda *args, **kwargs: next(validate_results))
    monkeypatch.setattr("builtins.input", lambda *args, **kwargs: next(inputs))
    monkeypatch.setattr(
        yahoo_scraper,
        "parse_full_page",
        lambda *args, **kwargs: (bs4.BeautifulSoup("<html></html>", "lxml"), None),
    )
    monkeypatch.setattr(
        yahoo_scraper,
        "get_links",
        lambda *args, **kwargs: (["https://example.com/matchup/1"], ["/team/1"]),
    )
    monkeypatch.setattr(
        runtime.schedule_scraper,
        "get_schedule",
        lambda start_date=None, end_date=None, start_date_override=None: (
            {"BOS": {"GL": 3}},
            None,
        ),
    )
    monkeypatch.setattr(cli.xlsxwriter, "Workbook", workbook)
    monkeypatch.setattr(runtime, "build_roster_context", lambda *args, **kwargs: "context")
    monkeypatch.setattr(
        runtime.roster_workflow,
        "process_links",
        lambda *args, **kwargs: process_calls.append((args, kwargs)),
    )
    monkeypatch.setattr(cli.core_output, "get_filename", lambda: "reports/test.xlsx")
    monkeypatch.setattr(
        cli.core_output, "open_file", lambda filename: opened_files.append(filename)
    )

    cli.main()

    assert len(process_calls) == 1
    args, _ = process_calls[0]
    assert args[3] == cli.FORMAT_CHOICES["xlsx"]
    assert args[4] == {"stat1": "AS", "stat2": "AS_2025"}
    assert opened_files == ["reports/test.xlsx"]


def test_main_reuses_working_proxy_across_xlsx_steps(monkeypatch):
    validate_results = iter(
        [
            cli.SEASON_CHOICES["in_season"],
            "Y",
            cli.FORMAT_CHOICES["xlsx"],
            cli.FULL_STATS_OUTPUT_CHOICES["xlsx"],
        ]
    )
    inputs = iter(["19715", "", ""])
    parse_calls = []
    schedule_calls = []
    process_calls = []

    stable_proxy = {"http": "9.9.9.9:80", "https": "9.9.9.9:80"}

    workbook = type(
        "WorkbookSpy",
        (),
        {
            "__init__": lambda self, filename: setattr(self, "filename", filename),
            "add_worksheet": lambda self, name: type("WorksheetSpy", (), {"name": name})(),
            "close": lambda self: None,
        },
    )

    monkeypatch.setattr(cli, "validate_input", lambda *args, **kwargs: next(validate_results))
    monkeypatch.setattr("builtins.input", lambda *args, **kwargs: next(inputs))
    monkeypatch.setattr(cli.proxies_scraper, "scrape_proxies", lambda: [stable_proxy])
    monkeypatch.setattr(
        yahoo_scraper,
        "parse_full_page",
        lambda link, proxies, proxy=None, params=None: (
            parse_calls.append({"link": link, "proxy": proxy})
            or bs4.BeautifulSoup("<html></html>", "lxml"),
            stable_proxy,
        ),
    )
    monkeypatch.setattr(
        yahoo_scraper,
        "get_links",
        lambda *args, **kwargs: (["https://example.com/matchup/1"], ["/team/1"]),
    )
    monkeypatch.setattr(
        runtime.schedule_scraper,
        "get_schedule",
        lambda start_date=None, end_date=None, start_date_override=None: (
            schedule_calls.append(
                {
                    "start_date": start_date,
                    "end_date": end_date,
                    "start_date_override": start_date_override,
                }
            )
            or ({"BOS": {"GL": 3}}, None)
        ),
    )
    monkeypatch.setattr(cli.xlsxwriter, "Workbook", workbook)
    monkeypatch.setattr(runtime, "build_roster_context", lambda *args, **kwargs: "context")
    monkeypatch.setattr(
        runtime.roster_workflow,
        "process_links",
        lambda *args, **kwargs: process_calls.append(kwargs) or kwargs["proxy"],
    )
    monkeypatch.setattr(cli.core_output, "get_filename", lambda: "reports/test.xlsx")
    monkeypatch.setattr(cli.core_output, "open_file", lambda filename: None)

    cli.main()

    assert parse_calls[0]["proxy"] is None
    assert schedule_calls[0]["start_date"] is None
    assert schedule_calls[0]["end_date"] is None
    assert schedule_calls[0]["start_date_override"] is None
    assert process_calls[0]["proxy"] == stable_proxy


def test_main_passes_schedule_start_date_override_to_schedule_scraper(monkeypatch):
    validate_results = iter(
        [
            cli.SEASON_CHOICES["in_season"],
            "n",
            cli.FORMAT_CHOICES["xlsx"],
            cli.FULL_STATS_OUTPUT_CHOICES["xlsx"],
        ]
    )
    inputs = iter(["19715", "", "2026-10-02"])
    override_date = datetime.date(2026, 10, 2)
    schedule_calls = []

    workbook = type(
        "WorkbookSpy",
        (),
        {
            "__init__": lambda self, filename: setattr(self, "filename", filename),
            "add_worksheet": lambda self, name: type("WorksheetSpy", (), {"name": name})(),
            "close": lambda self: None,
        },
    )

    monkeypatch.setattr(cli, "validate_input", lambda *args, **kwargs: next(validate_results))
    monkeypatch.setattr("builtins.input", lambda *args, **kwargs: next(inputs))
    monkeypatch.setattr(
        yahoo_scraper,
        "parse_full_page",
        lambda *args, **kwargs: (bs4.BeautifulSoup("<html></html>", "lxml"), None),
    )
    monkeypatch.setattr(
        yahoo_scraper,
        "get_links",
        lambda *args, **kwargs: (["https://example.com/matchup/1"], ["/team/1"]),
    )
    monkeypatch.setattr(
        runtime.schedule_scraper,
        "get_schedule",
        lambda start_date=None, end_date=None, start_date_override=None: (
            schedule_calls.append(
                {
                    "start_date": start_date,
                    "end_date": end_date,
                    "start_date_override": start_date_override,
                }
            )
            or ({"BOS": {"GL": 3}}, None)
        ),
    )
    monkeypatch.setattr(cli.xlsxwriter, "Workbook", workbook)
    monkeypatch.setattr(runtime, "build_roster_context", lambda *args, **kwargs: "context")
    monkeypatch.setattr(runtime.roster_workflow, "process_links", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli.core_output, "get_filename", lambda: "reports/test.xlsx")
    monkeypatch.setattr(cli.core_output, "open_file", lambda filename: None)

    cli.main()

    assert schedule_calls[0]["start_date_override"] == override_date
    assert schedule_calls[0]["start_date"] is None
    assert schedule_calls[0]["end_date"] is None


def test_main_uses_matchup_date_range_for_longer_than_week_xlsx(monkeypatch):
    validate_results = iter(
        [
            cli.SEASON_CHOICES["in_season"],
            "n",
            cli.FORMAT_CHOICES["xlsx"],
            cli.FULL_STATS_OUTPUT_CHOICES["xlsx"],
        ]
    )
    inputs = iter(["19715", "", ""])
    schedule_calls = []

    workbook = type(
        "WorkbookSpy",
        (),
        {
            "__init__": lambda self, filename: setattr(self, "filename", filename),
            "add_worksheet": lambda self, name: type("WorksheetSpy", (), {"name": name})(),
            "close": lambda self: None,
        },
    )

    monkeypatch.setattr(cli, "validate_input", lambda *args, **kwargs: next(validate_results))
    monkeypatch.setattr("builtins.input", lambda *args, **kwargs: next(inputs))

    real_date = datetime.date

    class FakeDate(datetime.date):
        @classmethod
        def today(cls):
            return cls(2026, 4, 1)

    monkeypatch.setattr(cli.datetime, "date", FakeDate)
    monkeypatch.setattr(
        yahoo_scraper,
        "parse_full_page",
        lambda *args, **kwargs: (bs4.BeautifulSoup("<html></html>", "lxml"), None),
    )
    monkeypatch.setattr(
        yahoo_scraper,
        "get_links",
        lambda *args, **kwargs: (["https://example.com/matchup/1"], ["/team/1"]),
    )
    monkeypatch.setattr(
        yahoo_scraper,
        "get_matchup_date_range",
        lambda *args, **kwargs: ((datetime.date(2026, 3, 25), datetime.date(2026, 4, 4)), None),
    )
    monkeypatch.setattr(
        runtime.schedule_scraper,
        "get_schedule",
        lambda start_date=None, end_date=None, start_date_override=None: (
            schedule_calls.append(
                {
                    "start_date": start_date,
                    "end_date": end_date,
                    "start_date_override": start_date_override,
                }
            )
            or ({"BOS": {"GL": 3}}, None)
        ),
    )
    monkeypatch.setattr(cli.xlsxwriter, "Workbook", workbook)
    monkeypatch.setattr(runtime, "build_roster_context", lambda *args, **kwargs: "context")
    monkeypatch.setattr(runtime.roster_workflow, "process_links", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli.core_output, "get_filename", lambda: "reports/test.xlsx")
    monkeypatch.setattr(cli.core_output, "open_file", lambda filename: None)

    cli.main()

    assert schedule_calls[0]["start_date"] == real_date(2026, 4, 1)
    assert schedule_calls[0]["end_date"] == datetime.date(2026, 4, 4)
    assert schedule_calls[0]["start_date_override"] is None


def test_main_falls_back_to_weekly_schedule_when_matchup_range_not_detected(monkeypatch):
    validate_results = iter(
        [
            cli.SEASON_CHOICES["in_season"],
            "n",
            cli.FORMAT_CHOICES["xlsx"],
            cli.FULL_STATS_OUTPUT_CHOICES["xlsx"],
        ]
    )
    inputs = iter(["19715", "", ""])
    schedule_calls = []

    workbook = type(
        "WorkbookSpy",
        (),
        {
            "__init__": lambda self, filename: setattr(self, "filename", filename),
            "add_worksheet": lambda self, name: type("WorksheetSpy", (), {"name": name})(),
            "close": lambda self: None,
        },
    )

    monkeypatch.setattr(cli, "validate_input", lambda *args, **kwargs: next(validate_results))
    monkeypatch.setattr("builtins.input", lambda *args, **kwargs: next(inputs))
    monkeypatch.setattr(
        yahoo_scraper,
        "parse_full_page",
        lambda *args, **kwargs: (bs4.BeautifulSoup("<html></html>", "lxml"), None),
    )
    monkeypatch.setattr(
        yahoo_scraper,
        "get_links",
        lambda *args, **kwargs: (["https://example.com/matchup/1"], ["/team/1"]),
    )
    monkeypatch.setattr(
        yahoo_scraper, "get_matchup_date_range", lambda *args, **kwargs: (None, None)
    )
    monkeypatch.setattr(
        runtime.schedule_scraper,
        "get_schedule",
        lambda start_date=None, end_date=None, start_date_override=None: (
            schedule_calls.append(
                {
                    "start_date": start_date,
                    "end_date": end_date,
                    "start_date_override": start_date_override,
                }
            )
            or ({"BOS": {"GL": 3}}, None)
        ),
    )
    monkeypatch.setattr(cli.xlsxwriter, "Workbook", workbook)
    monkeypatch.setattr(runtime, "build_roster_context", lambda *args, **kwargs: "context")
    monkeypatch.setattr(runtime.roster_workflow, "process_links", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli.core_output, "get_filename", lambda: "reports/test.xlsx")
    monkeypatch.setattr(cli.core_output, "open_file", lambda filename: None)

    cli.main()

    assert schedule_calls[0]["start_date"] is None
    assert schedule_calls[0]["end_date"] is None
    assert schedule_calls[0]["start_date_override"] is None


def test_prompt_schedule_start_date_override_returns_none_on_blank(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda *args, **kwargs: "")

    assert cli.prompt_schedule_start_date_override() is None


def test_prompt_schedule_start_date_override_parses_valid_date(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda *args, **kwargs: "2026-10-02")

    assert cli.prompt_schedule_start_date_override() == datetime.date(2026, 10, 2)


def test_prompt_schedule_start_date_override_reprompts_on_invalid_date(monkeypatch, capsys):
    inputs = iter(["not-a-date", "2026-10-02"])
    monkeypatch.setattr("builtins.input", lambda *args, **kwargs: next(inputs))

    result = cli.prompt_schedule_start_date_override()

    assert result == datetime.date(2026, 10, 2)
    assert cli.SCHEDULE_START_DATE_INVALID_MESSAGE in capsys.readouterr().out


def test_prompt_full_stats_output_retries_invalid_choice(monkeypatch):
    choices = iter([None, cli.FULL_STATS_OUTPUT_CHOICES["google_sheets"]])
    monkeypatch.setattr(cli, "validate_input", lambda *args, **kwargs: next(choices))

    assert cli.prompt_full_stats_output() == cli.FULL_STATS_OUTPUT_CHOICES["google_sheets"]


def test_get_league_name_reads_page_title():
    soup = bs4.BeautifulSoup(
        "<html><head><title>FNH 26-27 | Fantasy Hockey | Yahoo! Sports</title></head></html>",
        "lxml",
    )

    assert cli.get_league_name(soup) == "FNH 26-27"
    assert cli.get_league_name(bs4.BeautifulSoup("<html></html>", "lxml")) == ""


def test_build_google_league_config_uses_cli_values():
    soup = bs4.BeautifulSoup(
        "<html><head><title>FNH 26-27 | Fantasy Hockey</title></head></html>",
        "lxml",
    )

    config = cli.build_google_league_config(
        "11249",
        soup,
        cli.SEASON_MODES[cli.SEASON_CHOICES["just_started"]],
        datetime.date(2026, 10, 2),
    )

    assert config == cli.league_sheet_config.LeagueConfig(
        league_id="11249",
        league_name="FNH 26-27",
        season="just_started",
        start_date_override="2026-10-02",
    )


@pytest.mark.parametrize("week_input,week", [("", "current"), ("2", "next")])
def test_main_full_stats_google_sheets_resolves_spreadsheet_and_uses_google_sink(
    monkeypatch, capsys, week_input, week
):
    validate_results = iter(
        [
            cli.SEASON_CHOICES["in_season"],
            "n",
            cli.FORMAT_CHOICES["xlsx"],
            cli.FULL_STATS_OUTPUT_CHOICES["google_sheets"],
        ]
    )
    inputs = iter(["11249", week_input, ""])
    league_soup = bs4.BeautifulSoup(
        "<html><head><title>FNH 26-27 | Fantasy Hockey</title></head></html>",
        "lxml",
    )
    sheets_service = object()
    drive_service = object()
    resolver_calls = []
    sink_calls = []
    process_calls = []

    class SinkSpy:
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

    sink = SinkSpy()
    monkeypatch.setattr(cli, "validate_input", lambda *args, **kwargs: next(validate_results))
    monkeypatch.setattr("builtins.input", lambda *args, **kwargs: next(inputs))
    monkeypatch.setattr(
        yahoo_scraper, "parse_full_page", lambda *args, **kwargs: (league_soup, None)
    )
    monkeypatch.setattr(
        yahoo_scraper,
        "get_links",
        lambda *args, **kwargs: (["https://example.com/matchup/1"], ["/team/1"]),
    )
    monkeypatch.setattr(
        yahoo_scraper, "get_matchup_date_range", lambda *args, **kwargs: (None, None)
    )
    monkeypatch.setattr(
        runtime.schedule_scraper,
        "get_schedule",
        lambda **kwargs: ({"BOS": {"GL": 3}}, None),
    )
    monkeypatch.setattr(cli.google_api_auth, "sheet_service", lambda: sheets_service)
    monkeypatch.setattr(cli.google_api_auth, "drive_service", lambda: drive_service)
    monkeypatch.setattr(
        cli.league_spreadsheets,
        "resolve_league_spreadsheet",
        lambda sheets, drive, config: resolver_calls.append((sheets, drive, config)) or "sheet-123",
    )
    monkeypatch.setattr(
        cli.stats_sinks,
        "GoogleSheetsStatsSink",
        lambda sheets, spreadsheet_id, config: (
            sink_calls.append((sheets, spreadsheet_id, config)) or sink
        ),
    )
    monkeypatch.setattr(
        cli.stats_sinks,
        "XlsxStatsSink",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("xlsx sink should not be created")
        ),
    )
    monkeypatch.setattr(
        cli.xlsxwriter,
        "Workbook",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("xlsx workbook should not be created")
        ),
    )
    monkeypatch.setattr(
        runtime,
        "build_roster_context",
        lambda stats_sink, *args: ("context", stats_sink),
    )
    monkeypatch.setattr(
        runtime.roster_workflow,
        "process_links",
        lambda *args, **kwargs: process_calls.append((args, kwargs)) or None,
    )
    monkeypatch.setattr(
        cli.core_output,
        "open_file",
        lambda filename: (_ for _ in ()).throw(AssertionError("local file should not be opened")),
    )

    if week == "next":
        from roster_scraper.services import matchup_week

        selection = matchup_week.MatchupSelection(
            11,
            datetime.date(2026, 12, 7),
            datetime.date(2026, 12, 13),
            ["https://example.com/matchup?week=11"],
            ["/team/1"],
        )
        monkeypatch.setattr(
            cli.application.matchup_week,
            "resolve_next_matchups",
            lambda *args, **kwargs: (selection, None),
        )
    cli.main()

    assert len(resolver_calls) == 1
    _, _, config = resolver_calls[0]
    assert config.league_id == "11249"
    assert config.league_name == "FNH 26-27"
    assert config.season == "in_season"
    assert config.matchup_week == week
    assert config.start_date_override is None
    assert sink_calls == [(sheets_service, "sheet-123", config)]
    assert process_calls[0][0][0] == ("context", sink)
    assert sink.closed is True
    assert "https://docs.google.com/spreadsheets/d/sheet-123" in capsys.readouterr().out
