class Agent2NotConfigured(RuntimeError):
    pass


def evaluate_user_exposure(user_id: str, events: list[dict], window_days: int) -> dict:
    # The provided source dump does not contain the Agent 2 implementation/schema.
    # Replace this adapter with a call to the real Agent 2 package.
    raise Agent2NotConfigured(
        "Agent 2 implementation is missing. Add the real Agent 2 package and map its input/output schema here."
    )
