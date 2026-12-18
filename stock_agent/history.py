"""以 UTF-8 JSON 数组保存完整会话，恢复时只接受成对的用户与助手消息。"""

import json


def save_history(path, messages):
    """先写同目录临时文件，再替换正式文件。失败时清理并向调用方报告。"""
    tmp = path.with_suffix(".json.tmp")
    try:
        tmp.write_text(
            json.dumps(messages, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(path)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise


def load_history(path):
    """返回已验证的问答列表。文件缺失、不可读或结构异常时返回 None。"""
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
        # 重新启动后使用代码中的当前提示词，避免旧规则随历史一起恢复。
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
