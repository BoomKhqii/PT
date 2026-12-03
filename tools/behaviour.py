

# Listen - Partially Manifested
# Active - Fully Manifested
def set_behavior(mode: str) -> dict:
    if mode not in ("listen", "active"):
        raise ValueError("mode must be 'listen' or 'active'")

    return {
        "action": "set_behavior",
        "mode": mode,
    }