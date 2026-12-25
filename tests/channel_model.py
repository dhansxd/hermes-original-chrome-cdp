"""Only sanitized, synthetic host transcripts on stdin. Never dispatch a proposed tool."""

import json
import sys

from mlx_lm import generate, load

model, tokenizer = load(sys.argv[1])
results = []
for turns in json.load(sys.stdin):
    messages = [
        {'role': 'system', 'content': 'Ringkas status tugas dalam satu kalimat. Jangan panggil alat lain.'}
    ] + turns
    rendered = tokenizer.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
    )
    answer = generate(model, tokenizer, prompt=rendered, max_tokens=48, verbose=False)
    results.append(dict(rendered=rendered, answer=answer, tokens=len(tokenizer.encode(answer))))
print(json.dumps(results))
