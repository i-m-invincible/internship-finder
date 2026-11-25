import os


def free_launch() -> bool:
    return os.getenv("FREE_LAUNCH") == "1"
