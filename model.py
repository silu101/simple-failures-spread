"""The model: a real one through vLLM, or a pretend one for testing without a GPU."""
import random
import zlib


class VLLM:
    def __init__(self, spec, settings):
        from vllm import LLM
        self.settings = settings
        self.llm = LLM(model=spec["repo"], revision=spec["revision"], tokenizer_revision=spec["revision"],
                       max_model_len=settings["max_model_len"], gpu_memory_utilization=0.92,
                       limit_mm_per_prompt={"image": 0, "video": 0, "audio": 0})
        self.tokenizer = self.llm.get_tokenizer()

    def wrap(self, call):
        """The exact text the model sees. No system prompt; hidden thinking is off.

        It ends with the start of the model's own reply: '####' for answer only, so there is no room for working.
        """
        chat = self.tokenizer.apply_chat_template([{"role": "user", "content": call["prompt"]}], tokenize=False,
                                                  add_generation_prompt=True, enable_thinking=False)
        return chat + call["reply_start"]

    def ask(self, calls):
        from vllm import SamplingParams
        params = [SamplingParams(seed=c["seed"], max_tokens=self.settings["max_tokens"][c["mode"]],
                                 **self.settings["sampling"]) for c in calls]
        # The wrapped text already starts with the start token, so it must not be added twice.
        inputs = [{"prompt_token_ids": self.tokenizer.encode(self.wrap(c), add_special_tokens=False)}
                  for c in calls]
        outputs = [o.outputs[0] for o in self.llm.generate(inputs, params)]
        return [(o.text, o.finish_reason, len(o.token_ids)) for o in outputs]


class Pretend:
    """Always fails about 15% of steps in the same way, and formats answers in messy ways."""

    def wrap(self, call):
        return call["prompt"] + call["reply_start"]

    def ask(self, calls):
        from questions import finish, step_answer
        replies = []
        for c in calls:
            item, value = c["item"], step_answer(c["item"])
            if random.Random(zlib.crc32(item["id"].encode())).random() < 0.15 and not c["version"].startswith("later"):
                value = value + 100 if isinstance(value, int) else chr((ord(value) - 96) % 26 + 97)
            answer = finish(item["skill"], c["version"], value)
            shape = random.Random(c["seed"]).choice(["#### {}", "#### **{}**", "#### <{}>", "####\n{}"])
            working = "Let me work it out.\n" if c["mode"] == "steps" else ""
            replies.append(((working + shape.format(answer)).removeprefix(c["reply_start"]), "stop", 10))
        return replies


def load(name, settings):
    return Pretend() if name == "pretend" else VLLM(settings["models"][name], settings)
