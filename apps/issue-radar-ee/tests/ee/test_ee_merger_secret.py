"""The merger's secret kept out of the crews' reach: the ``crew-vault`` credential
kind (Kiro Crew's own secrets vault, hidden from the agent sandbox) and the
``merger_secret_crew_readable`` warning of ``GET /setup/check``."""

from __future__ import annotations

import pytest

from kirocrew_ee.issue_radar.backend import ee_creds
from kirocrew_ee.issue_radar.backend import ee_setup_routes as setup


class _Value:
    def __init__(self, v: str) -> None:
        self._v = v

    def reveal(self) -> str:
        return self._v


class _Vault:
    store: dict[str, str] = {}

    def __init__(self, config_dir) -> None:
        self.config_dir = config_dir

    def get(self, name):
        return _Value(self.store[name]) if name in self.store else None


@pytest.fixture
def vault(monkeypatch, tmp_path):
    import kiro_crew.config.paths as paths
    import kiro_crew.secrets as secrets

    monkeypatch.setattr(secrets, "SecretVault", _Vault)
    monkeypatch.setattr(paths, "config_dir", lambda: tmp_path)
    _Vault.store = {"IR_EE_MERGER_TOKEN": "glpat-mergerVAULT0001"}
    return _Vault


def test_crew_vault_kind_reads_the_named_secret(vault):
    spec = {"kind": "crew-vault", "name": "IR_EE_MERGER_TOKEN"}
    assert ee_creds._read_crew_vault("stand-merger", spec) == "glpat-mergerVAULT0001"


def test_crew_vault_kind_missing_secret_is_unreadable_and_names_no_value(vault):
    with pytest.raises(ee_creds.CredentialError) as exc:
        ee_creds._read_crew_vault("stand-merger", {"kind": "crew-vault", "name": "OTHER"})
    assert exc.value.code == "credential_unreadable"
    assert "Settings -> Secrets" in exc.value.message
    assert "glpat-" not in exc.value.message


def test_crew_vault_spec_is_accepted_and_names_are_checked():
    assert setup._spec_from_body({"kind": "crew-vault", "name": "IR_EE_MERGER_TOKEN"}) == {
        "kind": "crew-vault", "name": "IR_EE_MERGER_TOKEN"}
    with pytest.raises(setup.SetupError):
        setup._spec_from_body({"kind": "crew-vault", "name": "a b"})
    with pytest.raises(setup.SetupError):
        setup._spec_from_body({"kind": "crew-vault", "name": "glpat-abc"})


def _roles(merger_spec, extra=None):
    creds = {"m": merger_spec, **(extra or {})}
    return {"credentials": creds,
            "forges": {"gl": {"kind": "gitlab", "host": "h", "roles": {"automation": "a"}}},
            "bindings": {"b": {"forge": "gl", "project": "g/p", "roles": {"merger": "m"}}}}


@pytest.mark.parametrize("spec", [
    {"kind": "file", "path": "/x/secrets.yaml", "key": "merger"},
    {"kind": "env", "name": "IR_EE_MERGER_TOKEN"},
])
def test_a_crew_readable_merger_secret_is_warned(spec):
    out = setup.merger_secret_warnings(_roles(spec))
    assert [w["code"] for w in out] == ["merger_secret_crew_readable"]
    assert out[0]["role"] == "merger"


def test_a_vault_merger_secret_is_not_warned(vault):
    assert setup.merger_secret_warnings(_roles({"kind": "crew-vault", "name": "IR_EE_MERGER_TOKEN"})) == []


def test_a_vault_merger_secret_this_vault_lacks_is_warned_missing(vault):
    """T18c: a second gateway gets the merger's token only while it works the binding."""
    out = setup.merger_secret_warnings(_roles({"kind": "crew-vault", "name": "IR_EE_OTHER"}))
    assert [(w["code"], w["role"]) for w in out] == [("merger_secret_missing", "merger")]
    assert "IR_EE_OTHER" in out[0]["detail"] and "glpat-" not in out[0]["detail"]


def test_a_github_app_merger_is_judged_by_its_private_key(vault):
    vault.store["K"] = "-----BEGIN PRIVATE KEY-----"
    app = {"kind": "github-app", "app_id": 1, "installation_id": 2, "private_key": "k"}
    assert setup.merger_secret_warnings(_roles(app, {"k": {"kind": "crew-vault", "name": "K"}})) == []
    assert setup.merger_secret_warnings(_roles(app, {"k": {"kind": "file", "path": "/x/k.pem"}}))
