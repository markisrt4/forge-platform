"""! @brief Deterministic comparative trial scheduling."""


def schedule_trials(active: list[int], repetitions: int, interleaved: bool) -> list[int]:
    """! @brief Schedule eligible cases without changing their identifiers.
    @param active Ordered eligible case identifiers.
    @param repetitions Number of trials per case.
    @param interleaved Rotate case order each repetition when enabled.
    @return Ordered case identifiers for all scheduled trials.
    """
    if interleaved:
        return [
            active[(j + r) % len(active)] for r in range(repetitions) for j in range(len(active))
        ]
    return [i for i in active for _ in range(repetitions)]
