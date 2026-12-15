"""Compatibility tests for the GitLab client facade boundaries."""

from kirocrew_ee.issue_radar.backend import gitlab_client as gl


def test_api_facade_injects_current_patch_bindings(monkeypatch):
    answer = object()
    patched_run = lambda *args, **kwargs: answer  # noqa: E731
    captured = {}

    def api_helper(path, **kwargs):
        captured["path"] = path
        captured.update(kwargs)
        return {"ok": True}

    monkeypatch.setattr(gl, "_glab_run", patched_run)
    monkeypatch.setattr(gl, "_PAGE_SIZE", 17)
    monkeypatch.setattr(gl, "_MAX_PAGES", 9)
    monkeypatch.setattr(gl._transport, "glab_api", api_helper)

    assert gl._glab_api("user", host="gitlab.com", paginate=True) == {"ok": True}
    # EE: _glab_api hands the transport a wrapper that keeps the last answer (a sign-in
    # proxy's web page, ee_via), so the binding is checked by calling it: the wrapper
    # must reach the patched _glab_run.
    assert captured["run"]() is answer
    assert captured["page_size"] == 17
    assert captured["max_pages"] == 9
