import pytest
import requests

from estado import sources


class _Resp:
    def __init__(self, status: int, body: bytes = b"{}"):
        self.status_code, self.content = status, body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(response=self)


def _serve(monkeypatch, statuses):
    calls, slept = [], []
    answers = iter(statuses)
    monkeypatch.setattr(sources._session, "get", lambda url, timeout: calls.append(url) or _Resp(next(answers)))
    monkeypatch.setattr(sources.time, "sleep", slept.append)
    return calls, slept


def test_patient_waits_out_a_long_outage(monkeypatch):
    calls, slept = _serve(monkeypatch, [503, 503, 503, 200])
    assert sources.get_json("http://x", sources.PATIENT) == {}
    assert len(calls) == 4 and slept == [30, 120, 300]


def test_quick_gives_up_after_three_tries(monkeypatch):
    calls, slept = _serve(monkeypatch, [503, 503, 503, 200])
    with pytest.raises(requests.HTTPError):
        sources.get_json("http://x")
    assert len(calls) == 3 and slept == [5, 10]


def test_missing_file_is_not_retried(monkeypatch):
    calls, slept = _serve(monkeypatch, [404, 200])
    with pytest.raises(requests.HTTPError):
        sources.get_json("http://x", sources.PATIENT)
    assert len(calls) == 1 and slept == []
