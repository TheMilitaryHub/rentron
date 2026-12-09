"""Publish application review controls only after submission is complete."""

import logging


async def publish_review_after_submission(staff_channel, embed, view, record_submission, grant_role):
    """Return (review message, role status, controls ready)."""
    message = await staff_channel.send(embed=embed)
    view.review_msg_id = message.id
    record_submission(message.id)
    role_status = await grant_role()

    try:
        await message.edit(view=view)
    except Exception:
        logging.exception("Could not activate application review controls on message %s", message.id)
        try:
            await staff_channel.send(
                f"Application review message {message.id} was saved, but its buttons could not "
                "be activated. Please refresh the review controls before deciding it."
            )
        except Exception:
            logging.exception("Could not alert staff about review controls on message %s", message.id)
        return message, role_status, False
    return message, role_status, True
