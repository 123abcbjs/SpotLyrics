import json

import pytest

from spotlyrics.agent_translation import (
    BUILTIN_AGENTS,
    AgentConfigStore,
    AgentTranslationError,
    AgentTranslationService,
    ModelProviderConfig,
    TranslationAgent,
)
from spotlyrics.models import LyricsLine, TrackInfo
from spotlyrics.settings import SettingsStore


def test_agent_config_store_encrypts_keys_and_persists_custom_agents(tmp_path):
    store = AgentConfigStore(SettingsStore(tmp_path))
    config = ModelProviderConfig("https://example.com/v1", "model", "top-secret")
    store.save_global_provider(config)
    custom = store.save_custom_agent(
        TranslationAgent("", "自定义", "描述", "提示词", False, False, "https://custom/v1", "m"),
        "custom-secret",
    )
    assert store.global_provider() == config
    assert store.provider_for(custom).api_key == "custom-secret"
    assert b"top-secret" not in store.credentials_path.read_bytes()
    assert "top-secret" not in store.provider_path.read_text(encoding="utf-8")
    assert any(agent.name == "自定义" for agent in store.agents())
    store.delete_custom_agent(custom.agent_id)
    assert not any(agent.name == "自定义" for agent in store.agents())


def test_builtin_agents_have_distinct_prompts():
    assert len(BUILTIN_AGENTS) == 4
    assert len({agent.system_prompt for agent in BUILTIN_AGENTS}) == 4
    assert all(agent.builtin for agent in BUILTIN_AGENTS)


def test_agent_translation_skips_chinese_lines_and_parses_json(monkeypatch):
    service = AgentTranslationService()
    captured = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({
                "choices": [{"message": {"content": '{"translations":[{"id":1000,"text":"你好"}]}'}}]
            }).encode()

    def urlopen(request, timeout):
        captured["body"] = json.loads(request.data)
        return Response()

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    result = service.translate(
        ModelProviderConfig("https://example.com/v1", "model", "key"),
        BUILTIN_AGENTS[0],
        TrackInfo("Song", "Artist"),
        (LyricsLine(1000, "Hello"), LyricsLine(2000, "已经是中文")),
    )
    assert result == {1000: "你好"}
    assert "已经是中文" not in captured["body"]["messages"][1]["content"]


def test_agent_translation_rejects_all_chinese_lyrics():
    with pytest.raises(AgentTranslationError, match="没有需要翻译"):
        AgentTranslationService().translate(
            ModelProviderConfig("https://example.com/v1", "model", "key"),
            BUILTIN_AGENTS[0],
            TrackInfo("Song", "Artist"),
            (LyricsLine(1000, "中文歌词"),),
        )


def test_agent_translation_rejects_incomplete_model_result():
    with pytest.raises(AgentTranslationError, match="不完整"):
        AgentTranslationService._parse(
            '{"translations":[{"id":1000,"text":"你好"}]}',
            {1000, 2000},
        )
