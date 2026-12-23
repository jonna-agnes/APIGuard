from apiguard import analytics
from apiguard.history import HistoryStore
from tests.conftest import make_result


def _sample():
    return [
        make_result(id="a", elapsed_ms=100),
        make_result(id="b", elapsed_ms=300, status_code=404, reason="Not Found", success=False, category="client_error"),
        make_result(id="c", elapsed_ms=3000, status_code=None, reason="", success=False, category="timeout",
                    timestamp="2026-12-18T10:05:00.000+05:30"),
    ]


def test_history_persists_and_reloads(tmp_path):
    path = tmp_path / "h.json"
    store = HistoryStore(path)
    for r in _sample():
        store.add(r)
    again = HistoryStore(path)
    again.load()
    assert [r.id for r in again.records] == ["a", "b", "c"]
    again.clear()
    assert not path.exists() and len(again) == 0


def test_corrupt_history_file_does_not_crash(tmp_path):
    path = tmp_path / "h.json"
    path.write_text("{not json", encoding="utf-8")
    store = HistoryStore(path)
    store.load()
    assert store.records == [] and store.load_error


def test_summary_and_charts_data():
    df = analytics.to_dataframe(_sample())
    s = analytics.summary(df)
    assert s["total"] == 3 and round(s["success_rate"], 1) == 33.3
    assert s["avg_ms"] == 200  # the timeout is left out: it never got an answer
    assert set(analytics.status_counts(df)["status"]) == {"200 OK", "404 Not Found", "Timed out"}
    assert list(analytics.response_times(df)["elapsed_ms"]) == [100, 300]


def test_empty_history():
    df = analytics.to_dataframe([])
    assert analytics.summary(df)["total"] == 0
