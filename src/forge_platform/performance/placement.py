"""! @brief Read-only benchmark placement eligibility."""


def placement_rejection(
    cpu: int | None, online: tuple[int, ...] | None, effective: tuple[int, ...] | None
) -> str | None:
    """! @brief Check live eligibility after cooldown, immediately before dispatch.
    @param cpu Optional requested logical processor.
    @param online Current sysfs online mask.
    @param effective Allowed CPUs of the launching thread.
    @return Rejection reason or None to proceed to child checks.
    """
    if cpu is not None:
        if online is not None and cpu not in online:
            return "cpu_offline"
        if effective is None:
            return "affinity_unavailable"
        if cpu not in effective:
            return "cpu_not_allowed"
    elif effective is not None and online is not None and set(effective).isdisjoint(online):
        return "no_online_allowed_cpu"
    return None
