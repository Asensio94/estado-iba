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
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise H.requests.HTTPError(str(self.status_code))


def _own_check(monkeypatch, served):
    """check() on estado-iba alone: a green diario.yml, and the panel it serves dated `served`."""
    pages = {f"{H.config.PAGES}/estado-iba/datos/hub.json": _Resp({"generated": served})}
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
    assert not _own_check(monkeypatch, "2026-10-14T08:15Z")
    found = _own_check(monkeypatch, "2026-10-12T08:15Z")
    assert [f.key for f in found] == ["estado-iba:viejo"] and "datos/hub.json" in found[0].text


def test_the_panel_that_cannot_be_read_is_a_problem(monkeypatch):
    monkeypatch.setattr(H, "SELF_DATA", "no/existe.json")
    assert [f.key for f in _own_check(monkeypatch, "2026-10-15T08:15Z")] == ["estado-iba:datos"]
