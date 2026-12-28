import os
keys = [k for k in os.environ if any(x in k.upper() for x in
        ("OPENAI", "ANTHROPIC", "DASHSCOPE", "QWEN", "BRAVE", "MODEL", "API_KEY"))]
for key in sorted(keys):
    print(key, "set" if os.environ.get(key) else "empty")
