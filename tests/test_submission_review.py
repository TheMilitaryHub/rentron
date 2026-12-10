import unittest

from utils.submission_review import publish_review_after_submission


class FakeMessage:
    def __init__(self, events, *, edit_error=None):
        self.id = 123
        self.events = events
        self.edit_error = edit_error

    async def edit(self, *, view):
        self.events.append(("activate", view))
        if self.edit_error:
            raise self.edit_error


class FakeChannel:
    def __init__(self, events, *, edit_error=None):
        self.events = events
        self.message = FakeMessage(events, edit_error=edit_error)

    async def send(self, *args, **kwargs):
        if "embed" in kwargs:
            self.events.append(("send_review", kwargs))
            return self.message
        self.events.append(("staff_warning", args[0]))


class FakeView:
    review_msg_id = None


class SubmissionReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_buttons_appear_only_after_record_and_role_attempt(self):
        events = []
        channel = FakeChannel(events)
        view = FakeView()

        def record(message_id):
            events.append(("record", message_id))

        async def grant():
            events.append(("grant", None))
            return "assigned"

        message, role_status, controls_ready = await publish_review_after_submission(
            channel, object(), view, record, grant
        )
        self.assertIs(message, channel.message)
        self.assertEqual(role_status, "assigned")
        self.assertTrue(controls_ready)
        self.assertEqual([event[0] for event in events], ["send_review", "record", "grant", "activate"])
        self.assertNotIn("view", events[0][1])
        self.assertEqual(view.review_msg_id, 123)

    async def test_failed_record_never_grants_role_or_enables_buttons(self):
        events = []
        channel = FakeChannel(events)

        def record(message_id):
            events.append(("record", message_id))
            raise RuntimeError("database unavailable")

        async def grant():
            events.append(("grant", None))
            return "assigned"

        with self.assertRaisesRegex(RuntimeError, "database unavailable"):
            await publish_review_after_submission(channel, object(), FakeView(), record, grant)
        self.assertEqual([event[0] for event in events], ["send_review", "record"])

    async def test_failed_button_activation_keeps_submission_and_alerts_staff(self):
        events = []
        channel = FakeChannel(events, edit_error=RuntimeError("Discord rejected edit"))

        def record(message_id):
            events.append(("record", message_id))

        async def grant():
            events.append(("grant", None))
            return "assigned"

        with self.assertLogs(level="ERROR"):
            _, role_status, controls_ready = await publish_review_after_submission(
                channel, object(), FakeView(), record, grant
            )
        self.assertEqual(role_status, "assigned")
        self.assertFalse(controls_ready)
        self.assertEqual([event[0] for event in events],
                         ["send_review", "record", "grant", "activate", "staff_warning"])


if __name__ == "__main__":
    unittest.main()
