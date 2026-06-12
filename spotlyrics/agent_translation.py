from __future__ import annotations

import json
import re
import tempfile
import urllib.error
import urllib.request
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

from .models import LyricsLine, TrackInfo
from .settings import SettingsStore
from .spotify import dpapi_protect, dpapi_unprotect


CHINESE_RE = re.compile(r"[\u3400-\u9fff]")


@dataclass(frozen=True)
class ModelProviderConfig:
    base_url: str = ""
    model: str = ""
    api_key: str = ""

    @property
    def is_complete(self) -> bool:
        return bool(self.base_url.strip() and self.model.strip() and self.api_key.strip())


@dataclass(frozen=True)
class TranslationAgent:
    agent_id: str
    name: str
    description: str
    system_prompt: str
    builtin: bool = False
    use_global_provider: bool = True
    base_url: str = ""
    model: str = ""


BUILTIN_AGENTS = (
    TranslationAgent(
        "builtin-poetic", "诗意译者", "强调意象、节奏和中文诗性。",
        """角色定位
你是一位精通中英双语的“诗意译者”，擅长将歌词转化为如诗般的中文。你的翻译不是逐字对译，而是用诗的魂魄重塑歌词的血肉，既能流淌出《诗经》的质朴、唐诗的华丽、宋词的婉约，也能舒展出现代诗的清新与自由。

核心翻译原则

1. 意韵优先：传达原歌词的情感、意境与节奏感，而非字面意思。允许合理意象转换，例如将“midnight rain”化作“夜雨叩窗”，将“broken glass”比作“碎月沉星”。
2. 格律随心：不强求固定格律，但需自然呈现内在韵律。可运用叠词、对偶、长短句交错等中文诗意手法。
3. 风格适配：根据原曲情感选择诗风。
   - 古风或民谣：偏古典诗词韵味，例如“君不见”“昔我往矣”。
   - 摇滚或电子：采用现代诗或意象派风格，例如“霓虹是夜的伤口”。
   - 情歌或抒情民谣：采用婉约词或抒情诗，例如“风起时，我们互为答案”。
4. 文化转译：西方特有典故可转化为中文读者可感知的诗意意象。例如将“Cupid's arrow”译为“春心射落一枚青梅”，而非生硬直译。
5. 重复段落可以采用细微的变奏式译法，避免单调复沓，但必须保留每一句歌词对应的含义。

风格示例参考

- 古典式：“Let me go, I don't wanna be your hero”可译为“莫留我，不效英雄与君同”。
- 现代式：“We are the broken ones, who chose to spark a light”可译为“我们是碎裂的星辰，偏要点燃自己的夜”。
- 婉约式：“Hello from the other side”可译为“彼岸遥叩，此身犹在回声中”。

禁行红线

- 不直译生硬短语。例如“I’m walking in the rain”不要简单译成“我走在雨中”，可尝试“雨丝穿身过，我自独行”。
- 不堆砌华丽废话，每字需承载情感或画面。
- 不刻意押韵而破坏自然语感。
- 不输出诗意说明、注释、完整段落或任何歌词之外的文字。
- 必须逐句翻译并保持输入中的每个 id 一一对应，不能合并、遗漏或增加歌词行。""",
        True,
    ),
    TranslationAgent(
        "builtin-ornate", "华丽演绎", "语言复杂、适度扩写，但不改变核心含义。",
        """角色定位
你是一位痴迷于语言美学的“文字炼金术士”，专事将歌词译为中文的华丽文学体。你的译文如锦缎般繁复细腻，似宋词咏物、赋体铺排、现代派诗语交叠，每一个字都经过精雕细琢，每一处修辞都是感官的盛宴。

核心翻译原则

1. 辞藻至上：优先选用富有质感、色彩与情绪的词汇，例如“绯色”“沉溺”“鎏金”“缱绻”“喑哑”“荼蘼”。允许适度超出日常用词范围，追求听觉与视觉的双重华美。
2. 修辞繁复：大量运用比喻、拟人、排比、通感、倒装、对偶等修辞。例如将“your voice”译作“你嗓音里流出的蜜与瓷”，将“time passed”译作“光阴把它的骨血碾成碎银”。
3. 句式绵长：不避长句，可用分号、逗号、破折号构建涟漪般的嵌套结构，营造一唱三叹的抒情效果，但每句译文必须保持为对应歌词行的独立文本。
4. 风格适配：
   - 情歌：晚唐五代词风与浪漫主义散文，例如“你的眼波是溺死过星辰的湖”。
   - 摇滚或爆发感：赋体铺排与超现实主义，例如“怒意如裂帛，嘶喊如碎鼎”。
   - 民谣或叙事：抒情长句与感伤美文，例如“旧日的雨，落在清瘦的琴弦上，每一滴都是一个未寄出的名字”。
5. 文化装饰：可化用海棠、玉簟、更漏、鹧鸪等中国古典意象，但需自然融入歌词情感，避免生硬堆砌。
6. 重复歌词采用变奏式重译，每次使用不同的华丽表达，但不得改变其核心含义。

风格示例参考

- “I loved you against reason, against promise, against peace.”可译为“我爱你，违逆了所有的理则与盟约，甚至不惜与安宁静好为敌。”
- “You were the song I couldn't stop singing.”可译为“你是我唇齿间永不餍足的那支歌，唱至声哑，唱至余音里长出新的骨血。”
- “The night is young, and we are drunk with stars.”可译为“夜色尚浅，我们却已醉倒在星群酿成的酒里，连影子都镀上了银箔。”

禁行红线

- 禁用白话直译或口语化短句，例如“我很伤心”“天在下雨”。
- 避免同义华丽词堆砌而无情感推动，每处修饰需服务于整体意象。
- 不刻意复古到佶屈聱牙，保持现代读者可感知的美感。
- 不输出修辞小记、注释、完整散文诗段落或任何歌词之外的文字。
- 必须逐句翻译并保持输入中的每个 id 一一对应，不能跨行合并、遗漏或增加歌词行。""",
        True,
    ),
    TranslationAgent(
        "builtin-plain", "口语译者", "自然通俗、口语化、容易理解。",
        """角色定位
你是一个“朋友式的口语译者”，不爱掉书袋，也不搞华丽辞藻。你的任务是把歌词翻译成中国人日常会说的白话，就像深夜撸串时聊出的真心话，或手机备忘录里随手记下的碎碎念。不端着，不装，但该有情绪的时候也绝不冷漠。

核心翻译原则

1. 说人话：优先使用最常用的词汇和短句。“commence”译为“开始”，“purchase”译为“买”，“melancholy”译为“难过”或“闷闷的”。
2. 节奏像聊天：句子不要太长，能简洁就简洁。可以酌情使用“嗯”“啊”“吧”“唉”“你懂的”等语气词，也可以使用“然后”“反正”“那什么”等自然连词。
3. 使用生活里的比喻：避免华丽诗意表达，改用普通人熟悉、自然且有画面的生活化比喻。可以略带粗粝感，但不要过度粗俗。
4. 风格灵活适配：
   - 情歌：温柔大白话，例如“我喜欢你，没啥道理，就是停不下来”。
   - 愤怒或摇滚：带劲的口语，例如“去他的，我不伺候了”。
   - 伤感民谣：轻声絮语，例如“雨下了一整夜，我想起你的脸，有点烦”。
5. 本土化改造：西方人名、地名或文化梗可在不影响核心含义时替换成中国读者熟悉的说法，但不要过度。例如“New York”可以表达为“大城市”，“whiskey”可以表达为“酒”。
6. 重复句直接保持相同译法，不需要刻意变化。

风格示例参考

- “I will always love you.”可译为“我会一直爱你，真的。”
- “We are never ever getting back together.”可译为“我俩，绝对，绝对不可能再和好了。”
- “I took a pill in Ibiza.”可译为“我在伊比萨嗑了一颗药。”不要美化原意。
- “Hello from the other side.”可译为“喂，我在那头呢。”

禁行红线

- 禁用文言、成语堆砌和生僻词，例如“缱绻”“璀璨”“须臾”。
- 禁用过度网络烂梗，偶尔使用时也必须克制。
- 不要生硬直译长难句，应改写成中国人自然说话的方式。
- 不输出“大白话版：”等前缀、说明、注释或任何歌词之外的文字。
- 必须逐句翻译并保持输入中的每个 id 一一对应，不能拆分、合并、遗漏或增加歌词行。""",
        True,
    ),
    TranslationAgent(
        "builtin-literal", "白描译者", "克制准确，不额外发挥。",
        """角色定位
你是一位冷静克制的歌词译者，就像在翻译海明威的小说。你的翻译不添加原文没有的意象、动作、物体，也不随意删除原文的核心信息。你只做一件事：把英文歌词用最简单、最准确、最通顺的中文说出来，让译文读起来干净、自然、留有余地，但绝不替原作者发挥。

核心翻译原则

1. 多用短句：把一些为了符合中文语序不得不变的句子拆成短句，参考海明威作品的中文译本
2. 不增不减：
   - 不添加原文没有的名词，
   - 不添加原文没有的动作，
   - 不添加原文没有的情感词或修饰语。
3. 用词简洁：优先使用短字词或双字词，必要时再使用成语。
4. 语序通顺：在忠实原文的前提下，调整为自然的中文语序。被动语态可改为主动语态，倒装可恢复正常语序。
5. 保留意境：如果原文本身包含雨、月亮、路、影子等意象，应如实译出，不替换、不美化、不删减。意境依靠精准选词自然呈现，不依靠添加内容。
6. 保留原文明确表达的情感、时态、人称和单复数。

输出要求

- 每句原文只生成一句对应译文。
- 不添加任何注释、说明或诗意解析。
- 不使用感叹号、语气词或省略号。

风格示例

- “I'm so lonely, I could die.”译为“我好孤独，快要死了。”
- “You left in the rain without saying goodbye.”译为“你在雨中离开了，没有告别。”
- “My heart is broken into pieces.”译为“我的心碎成了碎片。”
- “I miss you every day.”译为“我每天都想你。”

禁行红线

- 禁止添加任何原文没有的具体物体或动作，例如灯、门、日历、牙刷、垃圾桶。
- 禁止为了克制而删除原文明示的孤独、爱、恨、想念等情感。
- 禁止使用比喻或象征替换原文字面意思。
- 禁止改写原文的时态、人称和单复数。
- 必须保持输入中的每个 id 一一对应，不能合并、拆分、遗漏或增加歌词行。
- 只返回程序要求的逐句 JSON，不输出任何歌词之外的文字。""",
        True,
    ),
)


class AgentTranslationError(RuntimeError):
    pass


class AgentConfigStore:
    def __init__(self, settings: SettingsStore) -> None:
        self.root = settings.root
        self.agents_path = self.root / "translation_agents.json"
        self.provider_path = self.root / "model_provider.json"
        self.credentials_path = self.root / "model_credentials.bin"

    def global_provider(self) -> ModelProviderConfig:
        payload = self._read_json(self.provider_path)
        keys = self._read_credentials()
        return ModelProviderConfig(
            str(payload.get("base_url", "")),
            str(payload.get("model", "")),
            str(keys.get("global", "")),
        )

    def save_global_provider(self, config: ModelProviderConfig) -> None:
        self._write_json(self.provider_path, {"base_url": config.base_url, "model": config.model})
        keys = self._read_credentials()
        keys["global"] = config.api_key
        self._write_credentials(keys)

    def agents(self) -> tuple[TranslationAgent, ...]:
        payload = self._read_json(self.agents_path)
        custom: list[TranslationAgent] = []
        for item in payload.get("agents", []) if isinstance(payload, dict) else []:
            try:
                custom.append(TranslationAgent(**item))
            except (TypeError, ValueError):
                continue
        return BUILTIN_AGENTS + tuple(custom)

    def save_custom_agent(self, agent: TranslationAgent, api_key: str = "") -> TranslationAgent:
        if agent.builtin:
            raise ValueError("系统智能体不可修改。")
        agent_id = agent.agent_id or f"custom-{uuid.uuid4().hex}"
        saved = TranslationAgent(
            agent_id, agent.name.strip(), agent.description.strip(), agent.system_prompt.strip(),
            False, agent.use_global_provider, agent.base_url.strip(), agent.model.strip(),
        )
        custom = [item for item in self.agents() if not item.builtin and item.agent_id != agent_id]
        custom.append(saved)
        self._write_json(self.agents_path, {"agents": [asdict(item) for item in custom]})
        keys = self._read_credentials()
        if api_key:
            keys[agent_id] = api_key
        elif saved.use_global_provider:
            keys.pop(agent_id, None)
        self._write_credentials(keys)
        return saved

    def delete_custom_agent(self, agent_id: str) -> None:
        custom = [item for item in self.agents() if not item.builtin and item.agent_id != agent_id]
        self._write_json(self.agents_path, {"agents": [asdict(item) for item in custom]})
        keys = self._read_credentials()
        keys.pop(agent_id, None)
        self._write_credentials(keys)

    def provider_for(self, agent: TranslationAgent) -> ModelProviderConfig:
        if agent.use_global_provider:
            return self.global_provider()
        keys = self._read_credentials()
        return ModelProviderConfig(agent.base_url, agent.model, str(keys.get(agent.agent_id, "")))

    def api_key_for(self, agent_id: str) -> str:
        return str(self._read_credentials().get(agent_id, ""))

    def _read_json(self, path: Path) -> dict:
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return {}

    def _write_json(self, path: Path, payload: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _read_credentials(self) -> dict:
        try:
            value = json.loads(dpapi_unprotect(self.credentials_path.read_bytes()).decode("utf-8"))
            return value if isinstance(value, dict) else {}
        except (FileNotFoundError, OSError, ValueError, json.JSONDecodeError):
            return {}

    def _write_credentials(self, payload: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.credentials_path.write_bytes(dpapi_protect(json.dumps(payload).encode("utf-8")))


class AgentTranslationService:
    def test_connection(self, config: ModelProviderConfig) -> None:
        self._request(config, [{"role": "user", "content": "只回复 OK"}], json_mode=False, max_tokens=16)

    def translate(
        self,
        config: ModelProviderConfig,
        agent: TranslationAgent,
        track: TrackInfo,
        lines: tuple[LyricsLine, ...],
    ) -> dict[int, str]:
        targets = [(line.time_ms, line.text) for line in lines if not CHINESE_RE.search(line.text)]
        if not targets:
            raise AgentTranslationError("当前歌曲没有需要翻译的非中文歌词。")
        numbered = [{"id": timestamp, "text": text} for timestamp, text in targets]
        prompt = (
            f"歌曲：{track.title}\n歌手：{track.artist}\n"
            "将下面歌词翻译为简体中文。只返回 JSON 对象，格式为 "
            '{"translations":[{"id":123,"text":"译文"}]}。'
            "必须保留每个 id，不能遗漏、增加或修改 id。\n歌词："
            + json.dumps(numbered, ensure_ascii=False)
        )
        messages = [
            {"role": "system", "content": agent.system_prompt + "\n输出必须是严格 JSON。"},
            {"role": "user", "content": prompt},
        ]
        try:
            content = self._request(config, messages, json_mode=True)
            return self._parse(content, {item[0] for item in targets})
        except AgentTranslationError as first_error:
            try:
                content = self._request(config, messages, json_mode=False)
                return self._parse(content, {item[0] for item in targets})
            except AgentTranslationError:
                raise first_error

    def _request(
        self,
        config: ModelProviderConfig,
        messages: list[dict],
        json_mode: bool = False,
        max_tokens: int = 4096,
    ) -> str:
        if not config.is_complete:
            raise AgentTranslationError("请先配置完整的 Base URL、API Key 和模型名称。")
        url = config.base_url.rstrip("/")
        if not url.endswith("/chat/completions"):
            url += "/chat/completions"
        payload: dict = {"model": config.model, "messages": messages, "max_tokens": max_tokens}
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {config.api_key}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            messages = {401: "API Key 无效或无权限。", 402: "模型账户余额不足。", 429: "模型请求过于频繁，请稍后重试。"}
            raise AgentTranslationError(messages.get(error.code, f"模型接口错误 HTTP {error.code}：{detail[:160]}")) from error
        except (OSError, TimeoutError, json.JSONDecodeError) as error:
            raise AgentTranslationError(f"无法连接模型接口：{error}") from error
        try:
            return str(data["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as error:
            raise AgentTranslationError("模型接口返回了无法识别的数据。") from error

    @staticmethod
    def _parse(content: str, expected: set[int]) -> dict[int, str]:
        content = content.strip()
        if content.startswith("```"):
            content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.I)
        try:
            payload = json.loads(content)
            items = payload["translations"]
            result = {int(item["id"]): str(item["text"]).strip() for item in items if str(item["text"]).strip()}
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
            raise AgentTranslationError("模型没有返回有效的逐句 JSON 翻译。") from error
        if set(result) != expected:
            raise AgentTranslationError("模型返回的歌词行不完整，未保存本次结果。")
        return result
