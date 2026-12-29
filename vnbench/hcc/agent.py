"""The tool-use loop over OpenAI-compatible function calling (chat/completions `tools`), with the official limits: at most
12 tool calls per question; at the limit every further call gets LIMIT_NOTE, the model is told to answer now and tools are
switched off (tool_choice none). Tool results go back as JSON text. Same loop as vnbench/law/agent.py, with the hcc-vn
answer prompt (prompts.SYSTEM_TOOLS)."""
import json

from . import prompts as P


def run(chat, question, tools):
    """-> (answer, finish_reason, steps). chat: vnbench.client.Chat; tools: vnbench.tools.Tools for this question."""
    fx = [{'type': 'function', 'function': {'name': t['name'], 'description': t['description'], 'parameters': t['schema']}}
          for t in P.TOOLS]
    msgs = [{'role': 'system', 'content': P.SYSTEM_TOOLS + '\n' + P.TOOL_NOTE}, {'role': 'user', 'content': question}]
    steps, last = [], False
    while True:
        r = chat.create(msgs, tools=fx, **({'tool_choice': 'none'} if last else {}))
        m = r.choices[0].message
        calls = m.tool_calls or []
        if not calls or last:
            return m.content or '', r.choices[0].finish_reason, steps
        msgs.append({'role': 'assistant', 'content': m.content, 'tool_calls': [
            {'id': c.id, 'type': 'function', 'function': {'name': c.function.name, 'arguments': c.function.arguments}} for c in calls]})
        for c in calls:
            if tools.n >= P.MAX_TOOL_CALLS:
                res = {'error': P.LIMIT_NOTE}
            else:
                try:
                    args = json.loads(c.function.arguments or '{}')
                except ValueError:
                    args = {}
                res = tools.call(c.function.name, args)
            msgs.append({'role': 'tool', 'tool_call_id': c.id, 'content': json.dumps(res, ensure_ascii=False)})
        steps.append(len(calls))
        if tools.n >= P.MAX_TOOL_CALLS:
            last = True
            msgs.append({'role': 'user', 'content': P.LIMIT_NOTE})
