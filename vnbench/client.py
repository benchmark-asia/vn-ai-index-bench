"""One OpenAI-compatible chat client for answers, tool loops and the judge (any provider with an OpenAI-compatible
/chat/completions endpoint: OpenAI, vLLM, OpenRouter, Together, ...). Transient errors (429, 5xx, timeouts) back off and retry."""
import os
import random
import re
import time

TRANSIENT = re.compile(r'429|rate|overloaded|5\d\d|timeout|timed out|Connection', re.I)


class Chat:
    def __init__(self, model, base_url=None, api_key_env='OPENAI_API_KEY', max_tokens=None, extra=None, retries=6, timeout=900):
        import openai
        self.model, self.max_tokens, self.extra, self.retries = model, max_tokens, dict(extra or {}), retries
        self.client = openai.OpenAI(base_url=base_url, api_key=os.environ.get(api_key_env) or 'EMPTY', timeout=timeout,
                                    max_retries=0)

    def create(self, messages, **kw):
        args = dict(model=self.model, messages=messages, **self.extra, **kw)
        if self.max_tokens:
            args['max_tokens'] = self.max_tokens
        for k in range(self.retries):
            try:
                return self.client.chat.completions.create(**args)
            except Exception as e:                                  # noqa: BLE001 -- only transient errors are retried
                if 'tool_choice' in args and 'tool_choice' in str(e):      # some hosts refuse tool_choice none: the limit note in the messages says the same
                    del args['tool_choice']
                    continue
                if k == self.retries - 1 or not TRANSIENT.search(f'{type(e).__name__}: {e}'):
                    raise
                time.sleep(min(300, 15 * 2 ** k + random.random() * 5))
        raise RuntimeError('unreachable')

    def __call__(self, system, user, seed=None):
        """text reply to one system + user turn (the judge and the closed-book track)"""
        kw = {'seed': seed} if seed is not None else {}
        r = self.create([{'role': 'system', 'content': system}, {'role': 'user', 'content': user}], **kw)
        c = r.choices[0]
        return c.message.content or '', c.finish_reason


class ClaudeChat:
    """a judge on the Anthropic API (the blind judge of another maker); the same call as Chat, the seed is not used there"""
    def __init__(self, model, api_key_env='ANTHROPIC_API_KEY', max_tokens=16000, effort='high', retries=6, timeout=900):
        import anthropic
        self.model, self.max_tokens, self.extra = model, max_tokens, {'output_config': {'effort': effort}} if effort else {}
        self.client = anthropic.Anthropic(api_key=os.environ.get(api_key_env), max_retries=retries, timeout=timeout)

    def __call__(self, system, user, seed=None):
        r = self.client.messages.create(model=self.model, max_tokens=self.max_tokens, system=system, messages=[{'role': 'user', 'content': user}], **self.extra)
        return ''.join(b.text for b in r.content if b.type == 'text'), r.stop_reason


class GeminiChat:
    """a judge on the Gemini API (the judge of the third maker); the same call as Chat, the seed is not used there"""
    def __init__(self, model, api_key_env='GEMINI_API_KEY', max_tokens=12000, effort='high', retries=6, timeout=900):
        from google import genai
        from google.genai import types
        self.model, self.types, self.max_tokens, self.effort = model, types, max_tokens, effort
        self.client = genai.Client(api_key=os.environ.get(api_key_env) or 'EMPTY',
                                   http_options=types.HttpOptions(timeout=timeout * 1000, retry_options=types.HttpRetryOptions(attempts=retries)))

    def __call__(self, system, user, seed=None):
        for room in (self.max_tokens, max(32000, self.max_tokens)):           # the thinking can fill the room before a verdict comes: asked again with more
            cfg = self.types.GenerateContentConfig(system_instruction=system, max_output_tokens=room,
                                                   thinking_config=self.types.ThinkingConfig(thinking_level=self.effort) if self.effort else None)
            r = self.client.models.generate_content(model=self.model, contents=user, config=cfg)
            end = str(getattr(r.candidates[0], 'finish_reason', '') if r.candidates else '')
            if 'MAX_TOKENS' not in end:
                break
        return r.text or '', end
