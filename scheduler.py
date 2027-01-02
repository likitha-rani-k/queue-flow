# Single source of truth for picking the next patient in a department.
# Both live call_next and the ETA simulator call choose_next so estimates match reality.

SOURCE_EMERGENCY = "EMERGENCY"
SOURCE_URGENT = "URGENT"
SOURCE_PRIORITY = "PRIORITY"
SOURCE_NORMAL = "NORMAL"
SOURCE_REVIEW = "REVIEW"


def choose_next(
    emergency_front,
    urgent_front,
    priority_front,
    normal_front,
    review_front,
    new_since_review,
    last_was_aging_override,
    now,
    priority_aging_seconds,
    normal_aging_seconds,
):
    # Returns (source_key, is_aging_override) or (None, False) if every queue is empty.

    # Rule 1: Emergency front always goes first.
    if emergency_front is not None:
        return (SOURCE_EMERGENCY, False)

    # Rule 2: Urgent front goes next.
    if urgent_front is not None:
        return (SOURCE_URGENT, False)

    # Rule 3: Serve one report-review patient after 2 new patients were called.
    if new_since_review >= 2 and review_front is not None:
        return (SOURCE_REVIEW, False)

    # Rule 4: Aging — among Priority and Normal fronts past their limit, pick longest waiting.
    # If the previous call was already an aging override and Priority is waiting, skip once
    # so Priority patients are never starved by a stream of overdue Normal patients.
    skip_aging = last_was_aging_override and (priority_front is not None)
    if not skip_aging:
        chosen_source = None
        longest_wait = None

        if priority_front is not None and priority_front.queued_time is not None:
            priority_wait = now - priority_front.queued_time
            if priority_wait > priority_aging_seconds:
                chosen_source = SOURCE_PRIORITY
                longest_wait = priority_wait

        if normal_front is not None and normal_front.queued_time is not None:
            normal_wait = now - normal_front.queued_time
            if normal_wait > normal_aging_seconds:
                if longest_wait is None or normal_wait > longest_wait:
                    chosen_source = SOURCE_NORMAL
                    longest_wait = normal_wait

        if chosen_source is not None:
            return (chosen_source, True)

    # Rule 5: Priority front.
    if priority_front is not None:
        return (SOURCE_PRIORITY, False)

    # Rule 6: Normal front.
    if normal_front is not None:
        return (SOURCE_NORMAL, False)

    # Rule 7: Review front if nothing else is waiting.
    if review_front is not None:
        return (SOURCE_REVIEW, False)

    return (None, False)
