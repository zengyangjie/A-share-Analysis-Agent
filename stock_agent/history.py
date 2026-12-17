import json


def save_history(path, messages):
    tmp = path.with_suffix(".json.tmp")
    try:
        tmp.write_text(
            json.dumps(messages, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(path)
    except OSError as exc:
        print(f"历史保存失败：{exc}")


def load_history(path):
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"历史文件无法读取（{exc}），本次以新会话启动。")
        return None

    if not isinstance(data, list):
        print("历史文件结构异常，本次以新会话启动。")
        return None

    dialogue = []
    for msg in data:
        if not isinstance(msg, dict):
            print("历史文件结构异常，本次以新会话启动。")
            return None
        role, content = msg.get("role"), msg.get("content")
        if role == "system":
            continue
        if role not in ("user", "assistant") or not isinstance(content, str):
            print("历史文件结构异常，本次以新会话启动。")
            return None
        dialogue.append({"role": role, "content": content})

    if len(dialogue) % 2 != 0 or any(
        m["role"] != ("user" if i % 2 == 0 else "assistant")
        for i, m in enumerate(dialogue)
    ):
        print("历史文件轮次不完整，本次以新会话启动。")
        return None
    return dialogue
