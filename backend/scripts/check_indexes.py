"""核对当前正式馆藏与两份检索索引，发现不一致时返回退出码 1。"""

from scripts.rebuild_indexes import run


if __name__ == "__main__":
    run(check=True)
