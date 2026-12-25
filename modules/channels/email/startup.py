"""Email channel startup: the polling task."""

# Every 30 s the task looks for mailboxes whose own poll interval has passed;
# a mailbox is never polled twice at once (per-instance lock in channel.py).
POLL_TICK_SECONDS = 30


def register_email_tasks(task_registry) -> None:
    from modules.channels.email.channel import poll_all

    task_registry.register("email-poll", poll_all, interval=POLL_TICK_SECONDS, initial_delay=45)
