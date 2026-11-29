"""Unit tests for config system: env loading, SecretStr, validate=False."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from pydantic import BaseModel, ValidationError

from src.config import GraphConfig, GraphGlobalConfig, Settings, _resolve_env_vars

CONFIG_PATH = Path(__file__).resolve().parents[2] / "configs/default.yaml"


def _unknown_keys(raw: dict, model: type[BaseModel], prefix: str = "") -> list[str]:
    unknown = []
    for key, value in raw.items():
        field = model.model_fields.get(key)
        if field is None:
            unknown.append(f"{prefix}{key}")
            continue
        annotation = field.annotation
        if isinstance(annotation, type) and issubclass(annotation, BaseModel) and isinstance(value, dict):
            unknown.extend(_unknown_keys(value, annotation, prefix + key + "."))
    return unknown


class TestResolveEnvVars:
    def test_string_interpolation(self, monkeypatch):
        monkeypatch.setenv("MY_VAR", "hello")
        assert _resolve_env_vars("${MY_VAR}") == "hello"

    def test_missing_env_var_returns_empty_string(self, monkeypatch):
        monkeypatch.delenv("NO_SUCH_VAR", raising=False)
        assert _resolve_env_vars("${NO_SUCH_VAR}") == ""

    def test_nested_dict_interpolation(self, monkeypatch):
        monkeypatch.setenv("KEY_VAR", "secret-value")
        result = _resolve_env_vars({"llm": {"api_key": "${KEY_VAR}"}})
        assert result == {"llm": {"api_key": "secret-value"}}

    def test_non_env_string_unchanged(self):
        assert _resolve_env_vars("just a string") == "just a string"

    def test_list_values_interpolated(self, monkeypatch):
        monkeypatch.setenv("X", "val")
        assert _resolve_env_vars(["${X}", "literal"]) == ["val", "literal"]


class TestSettingsValidation:
    def test_raises_without_api_key(self, monkeypatch):
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        with pytest.raises(ValidationError):
            Settings(llm={"api_key": ""})

    def test_valid_with_api_key(self, monkeypatch):
        monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test-key")
        s = Settings()
        assert s.llm.api_key.get_secret_value() == "sk-test-key"

    def test_from_yaml_validate_false_no_key_required(self, monkeypatch):
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        # Should NOT raise even without an API key
        s = Settings.from_yaml(CONFIG_PATH, validate=False)
        assert s is not None

    def test_missing_config_file_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            Settings.from_yaml(tmp_path / "missing.yaml", validate=False)

    def test_secret_str_not_leaked_in_repr(self, monkeypatch):
        monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-very-secret")
        s = Settings()
        # SecretStr must not appear in repr/str
        assert "sk-very-secret" not in repr(s)
        assert "sk-very-secret" not in str(s)


class TestPathsConfig:
    def test_computed_properties(self, settings_no_validate):
        p = settings_no_validate.paths
        assert p.chunks_file.name == "chunks.json"
        assert p.graph_file.name == "knowledge_graph.json"
        assert p.communities_file.name == "communities.json"
        assert p.dense_dir.name == "dense"
        assert ".llm_cache" in str(p.llm_cache_dir)


class TestServerConfig:
    def test_auth_none_when_no_credentials(self, settings_no_validate):
        s = settings_no_validate.server
        assert s.auth is None

    def test_default_host_is_localhost(self, settings_no_validate):
        assert settings_no_validate.server.host == "127.0.0.1"


class TestDefaultDrift:
    def test_yaml_matches_code_defaults(self):
        """configs/default.yaml is the operational source; code defaults must match."""
        yaml_settings = Settings.from_yaml(CONFIG_PATH, validate=False)
        code_defaults = Settings.model_construct()
        yaml_data = yaml_settings.model_dump()
        code_data = code_defaults.model_dump()
        yaml_data["llm"].pop("api_key")
        code_data["llm"].pop("api_key")
        assert yaml_data == code_data

    def test_yaml_has_no_unknown_keys(self):
        raw = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
        assert _unknown_keys(raw, Settings) == []


class TestGraphConfig:
    def test_resolutions_must_not_be_empty(self):
        with pytest.raises(ValidationError):
            GraphConfig(resolutions=[])

    def test_resolutions_must_be_finite_and_positive(self):
        for value in (0.0, -1.0, float("nan"), float("inf")):
            with pytest.raises(ValidationError):
                GraphConfig(resolutions=[value])

    def test_max_community_levels_must_be_positive(self):
        with pytest.raises(ValidationError):
            GraphConfig(max_community_levels=0)


class TestGraphGlobalConfig:
    def test_prefilter_top_n_must_be_positive(self):
        with pytest.raises(ValidationError):
            GraphGlobalConfig(prefilter_top_n=0)

    def test_relevance_threshold_must_be_a_probability(self):
        for value in (-0.1, 1.1):
            with pytest.raises(ValidationError):
                GraphGlobalConfig(relevance_threshold=value)
