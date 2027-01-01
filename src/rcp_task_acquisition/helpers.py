def format_delay(delay: float) -> str:
    hour = delay // 3600
    rest = delay % 3600
    mins = rest // 60
    secs = rest % 60
    res = f"{secs} secs"
    if mins > 0:
        res = f" {mins} mins, {res}"
    if hour > 0:
        res = f" {hour} hs, {res}"
    return res
