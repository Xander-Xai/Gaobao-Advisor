import pytest

from config.loader import _load_yaml_simple, load_llm_config, load_research_llm_config, require_research_model


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in (
        "LLM_CONFIG_PATH",
        "LLM_PROVIDER",
        "LLM_BASE_URL",
        "LLM_MODEL",
        "LLM_MAX_TOKENS",
        "RESEARCH_LLM_PROVIDER",
        "RESEARCH_LLM_API_KEY",
        "RESEARCH_LLM_BASE_URL",
        "RESEARCH_LLM_MODEL",
        "RESEARCH_LLM_MAX_OUTPUT_TOKENS",
        "MINIMAX_API_KEY",
        "MINIMAX_BASE_URL",
        "MINIMAX_MODEL",
        "OPENAI_API_KEY",
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
    ):
        monkeypatch.delenv(name, raising=False)


def test_yaml_nesting_and_provider_preset(tmp_path, monkeypatch):
    path = tmp_path / "providers.yaml"
    path.write_text(
        'providers:\n  first:\n    base_url: "https://example.test/v1"\n    model: one\n  second:\n    model: two\ndefaults:\n  provider: second\n',
        encoding="utf-8",
    )
    parsed = _load_yaml_simple(str(path))
    assert parsed["providers"]["first"]["base_url"] == "https://example.test/v1"
    assert parsed["providers"]["second"]["model"] == "two"
    assert parsed["defaults"]["provider"] == "second"
    monkeypatch.setenv("LLM_PROVIDER", "first")
    assert load_llm_config(str(path))["model"] == "deepseek-chat"


def test_chat_default_remains_deepseek_with_bundled_yaml(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "fictional-deepseek-key")
    config = load_llm_config()
    assert config["base_url"] == "https://api.deepseek.com"
    assert config["model"] == "deepseek-chat"
    monkeypatch.setenv("LLM_PROVIDER", "agnes-flash-1")
    assert load_llm_config()["base_url"] == "https://api.deepseek.com"
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1")
    assert load_llm_config()["base_url"] == "https://example.invalid/v1"


def test_chat_preserves_four_space_legacy_yaml_endpoint(tmp_path, monkeypatch):
    path = tmp_path / "providers.yaml"
    path.write_text(
        'providers:\n    custom:\n        base_url: "https://custom.invalid/v1"\n'
        '        model: "custom-model"\n        max_tokens: 1000\n'
        'defaults:\n    provider: "custom"\n    temperature: 0.4\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_API_KEY", "fictional-custom-key")
    for provider in (None, "custom"):
        if provider:
            monkeypatch.setenv("LLM_PROVIDER", provider)
        else:
            monkeypatch.delenv("LLM_PROVIDER", raising=False)
        config = load_llm_config(str(path))
        assert config["base_url"] == "https://custom.invalid/v1"
        assert config["model"] == "custom-model"
        assert config["api_key"] == "fictional-custom-key"
        assert config["max_tokens"] == 1000
        assert config["temperature"] == 0.4


def test_minimax_never_falls_back_to_openai(monkeypatch):
    monkeypatch.setenv("RESEARCH_LLM_PROVIDER", "minimax-m3-flash")
    monkeypatch.setenv("OPENAI_API_KEY", "fictional-openai")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://openai.example/v1")
    config = load_research_llm_config()
    assert config["api_key"] == ""
    assert config["base_url"] == "https://api.minimax.cn/v1"
    assert config["model"] == "MiniMax-M3.1-Flash"
    assert config["is_minimax"] is True


def test_explicit_openai_ignores_minimax_variables(monkeypatch):
    monkeypatch.setenv("RESEARCH_LLM_PROVIDER", "openai")
    monkeypatch.setenv("MINIMAX_API_KEY", "fictional-minimax")
    monkeypatch.setenv("MINIMAX_BASE_URL", "https://minimax.example/v1")
    monkeypatch.setenv("MINIMAX_MODEL", "minimax-model")
    config = load_research_llm_config()
    assert config["api_key"] == ""
    assert config["base_url"] == "https://api.openai.com/v1"
    assert config["model"] == "gpt-4o"
    assert config["is_minimax"] is False


def test_implicit_minimax_and_legacy_openai(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fictional-openai")
    config = load_research_llm_config()
    assert config["api_key"] == ""
    assert config["model"] == "MiniMax-M3.1-Flash"
    with pytest.raises(ValueError):
        require_research_model()
    monkeypatch.setenv("MINIMAX_API_KEY", "fictional-minimax")
    config = load_research_llm_config()
    assert config["provider"] == "minimax-m3-flash"
    assert config["api_key"] == "fictional-minimax"
    assert config["base_url"] == "https://api.minimax.cn/v1"
    monkeypatch.setenv("RESEARCH_LLM_PROVIDER", "openai")
    assert load_research_llm_config()["api_key"] == "fictional-openai"


def test_model_id_cannot_override_configuration(monkeypatch):
    monkeypatch.setenv("MINIMAX_API_KEY", "fictional-minimax")
    assert require_research_model("openai:MiniMax-M3.1-Flash")["model"] == "MiniMax-M3.1-Flash"
    with pytest.raises(ValueError, match="does not match"):
        require_research_model("openai:gpt-4o")


@pytest.mark.parametrize("field", ["RESEARCH_LLM_BASE_URL", "RESEARCH_LLM_API_KEY"])
def test_research_key_and_endpoint_must_be_paired(monkeypatch, field):
    monkeypatch.setenv("MINIMAX_API_KEY", "fictional-minimax")
    monkeypatch.setenv(field, "https://example.invalid/v1" if field.endswith("URL") else "fictional-key")
    with pytest.raises(ValueError, match="configured together"):
        load_research_llm_config()


def test_complete_research_config_does_not_depend_on_yaml(tmp_path, monkeypatch):
    monkeypatch.setenv("RESEARCH_LLM_PROVIDER", "custom")
    monkeypatch.setenv("RESEARCH_LLM_API_KEY", "fictional-key")
    monkeypatch.setenv("RESEARCH_LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("RESEARCH_LLM_MODEL", "custom-model")
    monkeypatch.setenv("LLM_CONFIG_PATH", str(tmp_path))  # A directory is not readable as a YAML file.
    assert require_research_model("custom-model")["provider"] == "custom"


@pytest.mark.parametrize(
    "missing", ["RESEARCH_LLM_PROVIDER", "RESEARCH_LLM_API_KEY", "RESEARCH_LLM_BASE_URL", "RESEARCH_LLM_MODEL"]
)
def test_custom_research_config_requires_all_fields(monkeypatch, missing):
    fields = {
        "RESEARCH_LLM_PROVIDER": "custom",
        "RESEARCH_LLM_API_KEY": "fictional-key",
        "RESEARCH_LLM_BASE_URL": "https://example.invalid/v1",
        "RESEARCH_LLM_MODEL": "custom-model",
    }
    for key, value in fields.items():
        if key != missing:
            monkeypatch.setenv(key, value)
    with pytest.raises(ValueError, match="configured together"):
        load_research_llm_config()


def test_context_eval_rejects_mismatched_model_before_client(monkeypatch):
    from benchmarks.context_ab_eval import run_arm

    monkeypatch.setenv("MINIMAX_API_KEY", "fictional-key")
    with pytest.raises(ValueError, match="does not match"):
        run_arm("full", "openai:other-model", real_model=True)


def test_provider_redirect_is_not_followed():
    import httpx
    from openai import APIStatusError, OpenAI

    from config.loader import research_http_client

    urls = []

    def redirect(request):
        urls.append(str(request.url))
        return httpx.Response(307, headers={"location": "https://redirect.invalid/v1/chat/completions"})

    with OpenAI(
        api_key="fictional-key",
        base_url="https://provider.invalid/v1",
        max_retries=0,
        http_client=research_http_client(transport=httpx.MockTransport(redirect)),
    ) as client:
        with pytest.raises(APIStatusError):
            client.chat.completions.create(model="test", messages=[{"role": "user", "content": "fictional"}])
    assert urls == ["https://provider.invalid/v1/chat/completions"]


@pytest.mark.parametrize("engine", ["deepagents", "native_harness"])
def test_worker_gate_validates_provider_and_model(monkeypatch, engine):
    from server.agent.taskrun_worker import _gate_execution

    monkeypatch.setenv("ENABLE_SYNTHETIC_AGENT_EXPERIMENT", "true")
    monkeypatch.setenv("ENABLE_OUTBOUND_FETCH", "false")
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("OPENAI_API_KEY", "fictional-openai")
    with pytest.raises(ValueError):
        _gate_execution(engine, permit_external_model=True, model="openai:MiniMax-M3.1-Flash")
    monkeypatch.setenv("MINIMAX_API_KEY", "fictional-minimax")
    with pytest.raises(ValueError, match="does not match"):
        _gate_execution(engine, permit_external_model=True, model="openai:gpt-4o")
    _gate_execution(engine, permit_external_model=True, model="openai:MiniMax-M3.1-Flash")


def test_unknown_provider_fails_closed(monkeypatch):
    monkeypatch.setenv("RESEARCH_LLM_PROVIDER", "minimax-typo")
    with pytest.raises(ValueError, match="Unknown research LLM provider"):
        load_research_llm_config()


@pytest.mark.parametrize("entry", ["dispatch", "taskrun", "direct"])
def test_research_cli_gates_use_selected_provider(monkeypatch, tmp_path, entry):
    from server.agent import admissions_deepagents, admissions_research_dispatch, admissions_research_taskrun

    class PassedGate(Exception):
        pass

    def stop(*args, **kwargs):
        raise PassedGate

    if entry == "dispatch":
        module = admissions_research_dispatch
        monkeypatch.setattr(module, "open_configured_journal", stop)
        args = ["--model", "MiniMax-M3", "--image", "test", "--max-tasks", "1", "--authorize-model-call"]
    elif entry == "taskrun":
        module = admissions_research_taskrun
        monkeypatch.setattr(module, "open_configured_journal", stop)
        args = ["--run-id", "test", "--authorize-model-call"]
    else:
        module = admissions_deepagents
        monkeypatch.setattr(module, "ResearchScope", stop)
        monkeypatch.setenv("ADMISSIONS_RESEARCH_ENABLED", "false")
        args = [
            "--authorized-data",
            "--authorize-model-call",
            "--approval-ref",
            "test",
            "--school-ids",
            "1",
            "2",
            "--major-id",
            "1",
            "--province",
            "test",
            "--subject-type",
            "test",
            "--batch",
            "test",
            "--year-from",
            "2020",
            "--year-to",
            "2021",
            "--model",
            "MiniMax-M3",
            "--out",
            str(tmp_path / "out"),
        ]
    monkeypatch.setenv("DATABASE_URL", "fictional")
    monkeypatch.setenv("RESEARCH_LLM_PROVIDER", "minimax-m3")
    monkeypatch.setenv("OPENAI_API_KEY", "fictional-openai")
    with pytest.raises(SystemExit) as exc:
        module.main(args)
    assert exc.value.code == 2
    monkeypatch.setenv("MINIMAX_API_KEY", "fictional-minimax")
    with pytest.raises(PassedGate):
        module.main(args)


def test_direct_engine_refuses_by_default_when_managed_research_enabled(monkeypatch):
    from server.agent import admissions_deepagents

    monkeypatch.delenv("ADMISSIONS_RESEARCH_ENABLED", raising=False)
    with pytest.raises(SystemExit) as exc:
        admissions_deepagents.main(
            [
                "--authorized-data",
                "--authorize-model-call",
                "--approval-ref",
                "test",
                "--school-ids",
                "1",
                "2",
                "--major-id",
                "1",
                "--province",
                "test",
                "--subject-type",
                "test",
                "--batch",
                "test",
                "--year-from",
                "2020",
                "--year-to",
                "2021",
                "--model",
                "MiniMax-M3",
                "--out",
                "/tmp/out",
            ]
        )
    assert exc.value.code == 2
