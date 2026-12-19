from datetime import date

from estado import health as H

TODAY = date(2026, 10, 15)


def _wf(path=".github/workflows/diario.yml", state="active", conclusion="success"):
    return {"path": path, "state": state,
            "last": conclusion and {"conclusion": conclusion, "date": "2026-10-15", "url": "https://run"}}


def test_scheduled_ignores_commented_cron():
    assert H.scheduled("on:\n  schedule:\n    - cron: \"0 5 * * *\"\n")
    assert not H.scheduled("on:\n  # schedule:\n  #   - cron: \"0 5 15 9 *\"\n  workflow_dispatch:\n")


def test_workflow_findings():
    found = H.workflow_findings("r", TODAY, [_wf(), _wf("a/b/fallo.yml", conclusion="failure"),
                                             _wf("a/b/apagado.yml", state="disabled_inactivity"),
                                             _wf("a/b/mano.yml", state="disabled_manually"),
                                             _wf("a/b/nuevo.yml", conclusion=None)], TODAY)
    by = {f.key: f for f in found}
    assert set(by) == {"r:fallo.yml:fallo", "r:apagado.yml:inactivo", "r:mano.yml:disabled_manually"}
    assert by["r:mano.yml:disabled_manually"].level == "info"
    assert "gh workflow enable apagado.yml" in by["r:apagado.yml:inactivo"].text


def test_inactivity_warns_before_github_turns_the_cron_off():
    assert not H.workflow_findings("r", date(2026, 9, 1), [_wf()], TODAY)
    found = H.workflow_findings("r", date(2026, 8, 20), [_wf()], TODAY)
    assert [f.key for f in found] == ["r:inactividad"] and found[0].level == "aviso"
    assert not H.workflow_findings("r", date(2026, 1, 1), [_wf(state="disabled_manually")], TODAY)[1:]


def _doc(generated="2026-10-15T07:00Z", kind="fire"):
    return {"source": "r", "version": 1, "generated": generated, "coverage": {"label": "x", "sites": None},
            "signals": [{"id": "1", "kind": kind, "date": "2026-10-01", "title": "t", "url": "https://x",
                         "precision": "municipio", "municipalities": ["01001"]}]}


def test_signals_findings():
    assert not H.signals_findings("r", _doc(), TODAY, 3, True)
    assert [f.level for f in H.signals_findings("r", None, TODAY, 3, True)] == ["info"]
    assert not H.signals_findings("r", None, TODAY, 3, False)
    assert [f.key for f in H.signals_findings("r", _doc("2026-10-01T07:00Z"), TODAY, 3, True)] == ["r:viejo"]
    assert not H.signals_findings("r", _doc("2026-10-01T07:00Z"), TODAY, None, True)
    assert [f.key for f in H.signals_findings("r", _doc(kind="water_status"), TODAY, 3, True)] == ["r:tipo:water_status"]


def test_issue_plan():
    assert H.issue_plan(None, []) == "nothing"
    assert H.issue_plan(None, ["a"]) == "create"
    assert H.issue_plan(["a"], ["a"]) == "refresh"
    assert H.issue_plan(["a"], ["a", "b"]) == "comment"
    assert H.issue_plan(["a"], []) == "close"


def test_report_lists_the_quiet_ones():
    text = H.report([H.Finding("a", "error", "a:x", "roto"), H.Finding("b", "info", "b:y", "nota")], ["a", "b"], TODAY)
    assert "**a**: roto" in text and "## Sin novedad\n\nb" in text and "<details>" in text


class _Resp:
    def __init__(self, data, status=200):
        self.data, self.status_code, self.text = data, status, ""

    def json(self):
        if isinstance(self.data, Exception):
            raise self.data
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise H.requests.HTTPError(str(self.status_code))


FRESH, OLD = "2026-10-14T08:15Z", "2026-10-12T08:15Z"


def _served(value):
    return value if isinstance(value, _Resp) else _Resp({"generated": value})


def _own_check(monkeypatch, es, fr=FRESH):
    """check() on estado-iba alone: a green diario.yml, and the panels it serves dated `es` and `fr`
    (a date, or a whole response)."""
    pages = {f"{H.config.PAGES}/estado-iba/datos/hub.json": _served(es),
             f"{H.config.PAGES}/estado-iba/fr/datos/hub.json": _served(fr)}
    api = f"{H.config.API}/repos/{H.config.OWNER}/estado-iba"
    pages[api] = _Resp({"pushed_at": "2026-10-15T08:00:00Z", "default_branch": "main"})
    pages[f"{api}/actions/workflows"] = _Resp({"workflows": []})

    class S:
        def get(self, url, **kw):
            return pages.get(url, _Resp({}, 404))

    monkeypatch.setattr(H, "_session", lambda token: S())
    monkeypatch.setattr(H.config, "SIBLINGS", {"estado-iba": 2})
    return H.check(TODAY, None, set())


def test_a_green_run_does_not_count_as_published(monkeypatch):
    assert not _own_check(monkeypatch, FRESH)
    found = _own_check(monkeypatch, OLD)
    assert [f.key for f in found] == ["estado-iba:viejo"] and "datos/hub.json" in found[0].text


def test_each_country_panel_is_watched_on_its_own(monkeypatch):
    found = _own_check(monkeypatch, FRESH, OLD)  # the 18 Dec case: Spain lands, France stays behind
    assert [f.key for f in found] == ["estado-iba:fr:viejo"] and "`fr/datos/hub.json`" in found[0].text
    found = _own_check(monkeypatch, OLD, OLD)
    assert [f.key for f in found] == ["estado-iba:viejo", "estado-iba:fr:viejo"]


def test_a_panel_without_a_readable_date_is_a_problem(monkeypatch):
    for bad in (None, "", "ayer", "2026-13-45T08:15Z", 20261014):
        found = _own_check(monkeypatch, FRESH, bad)
        assert [(f.key, f.level) for f in found] == [("estado-iba:fr:fecha", "error")], bad
    assert [f.key for f in _own_check(monkeypatch, _Resp({}), FRESH)] == ["estado-iba:fecha"]
    assert [f.key for f in _own_check(monkeypatch, _Resp([]), FRESH)] == ["estado-iba:fecha"]


def test_the_panel_that_cannot_be_read_is_a_problem(monkeypatch):
    assert [f.key for f in _own_check(monkeypatch, FRESH, _Resp({}, 404))] == ["estado-iba:fr:datos"]
    assert [f.key for f in _own_check(monkeypatch, _Resp({}, 500), FRESH)] == ["estado-iba:datos"]
    bad_json = _Resp(H.requests.exceptions.JSONDecodeError("Expecting value", "<html>", 0))
    assert [f.key for f in _own_check(monkeypatch, FRESH, bad_json)] == ["estado-iba:fr:datos"]


def _issue_session(monkeypatch, issue):
    """A fake GitHub for sync_issue: `issue` is the open health issue (a dict) or None; calls are logged."""
    calls = []

    class S:
        def get(self, url, **kw):
            return _Resp([issue] if issue else [])

        def post(self, url, json=None, **kw):
            calls.append(("post", url.rsplit("/", 1)[-1], json))
            return _Resp({})

        def patch(self, url, json=None, **kw):
            calls.append(("patch", url.rsplit("/", 1)[-1], json))
            if issue and "body" in json:
                issue["body"] = json["body"]
            return _Resp({})

    monkeypatch.setattr(H, "_session", lambda token: S())
    return calls


def test_the_alert_goes_away_when_the_panel_is_fresh_again(monkeypatch):
    days = {k: _own_check(monkeypatch, *v) for k, v in
            {"fr old": (FRESH, OLD), "both old": (OLD, OLD), "es old": (OLD, FRESH), "fresh": (FRESH, FRESH)}.items()}
    calls = _issue_session(monkeypatch, None)
    assert H.sync_issue(days["fr old"], "informe", "o/r", "t") == "create"
    body = calls[0][2]["body"]
    assert '<!-- claves: ["estado-iba:fr:viejo"] -->' in body

    issue = {"number": 7, "title": H.ISSUE_TITLE, "body": body}
    calls = _issue_session(monkeypatch, issue)
    assert H.sync_issue(days["both old"], "informe", "o/r", "t") == "comment"
    assert calls[-1][2]["body"].startswith("Nuevo: `estado-iba:viejo`")

    calls = _issue_session(monkeypatch, issue)  # France recovers first: said, and only France
    assert H.sync_issue(days["es old"], "informe", "o/r", "t") == "comment"
    assert calls[-1][2]["body"].startswith("Resuelto: `estado-iba:fr:viejo`")
    assert '<!-- claves: ["estado-iba:viejo"] -->' in issue["body"]

    calls = _issue_session(monkeypatch, issue)  # then Spain: nothing left, the issue is closed
    assert H.sync_issue(days["fresh"], "informe", "o/r", "t") == "close"
    assert calls[-1] == ("patch", "7", {"state": "closed"})
