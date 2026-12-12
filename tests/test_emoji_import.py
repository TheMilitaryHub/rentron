import asyncio
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

import discord
from PIL import Image

from utils import emoji_import as imp


ID = 123456789012345678
ID2 = ID + 1
URL = f"https://cdn.discordapp.com/emojis/{ID}.png"


def image_bytes(animated=False):
    out = io.BytesIO()
    first = Image.new("RGB", (8, 8), "red")
    if animated:
        first.save(out, "GIF", save_all=True,
                   append_images=[Image.new("RGB", (8, 8), "blue")], duration=50, loop=0)
    else:
        first.save(out, "PNG")
    return out.getvalue()


def emoji(eid, name="wave", animated=False):
    return NS(id=eid, name=name, animated=animated)


class Guild:
    def __init__(self, gid=1, emojis=(), limit=50):
        self.id, self.emojis, self.emoji_limit = gid, list(emojis), limit
        self.calls = []
        self.errors = []

    async def fetch_emojis(self):
        return list(self.emojis)

    async def create_custom_emoji(self, *, name, image, reason):
        self.calls.append((name, image, reason))
        await asyncio.sleep(0)
        if self.errors:
            error = self.errors.pop(0)
            if error:
                raise error
        made = emoji(9000 + len(self.calls), name, imp._is_animated_gif(image))
        self.emojis.append(made)
        return made


class ParseTests(unittest.TestCase):
    def test_all_modes_and_mutual_exclusion(self):
        for kwargs, expected in [({"emojis": URL}, "emojis"),
                                 ({"message": "123"}, "message"),
                                 ({"csv": object()}, "csv")]:
            self.assertEqual(imp.validate_mode(**kwargs), expected)
        for kwargs in [{}, {"emojis": ""}, {"emojis": URL, "message": "123"},
                       {"message": "123", "csv": object()},
                       {"emojis": URL, "channel": object()},
                       {"message": "123", "name": "wave"}, {"csv": object(), "name": "wave"}]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                imp.validate_mode(**kwargs)

    def test_single_and_multiple_links_markup_and_override(self):
        one = imp.parse_pasted(URL, "My wave!")
        self.assertEqual((one[0].source_id, one[0].name), (ID, "My wave!"))
        batch = imp.parse_pasted(f"<:wave:{ID}>,\nhttps://media.discordapp.net/emojis/{ID2}.gif?size=96")
        self.assertEqual([x.source_id for x in batch], [ID, ID2])
        self.assertEqual([x.name for x in batch], ["wave", f"emoji_{ID2}"])
        for value in [f"{URL} {URL}", f"<:wave:{ID}> <a:wave:{ID}>"]:
            with self.assertRaisesRegex(ValueError, "one"):
                imp.parse_pasted(value, "override")

    def test_raw_ids_single_lists_separators_and_mixed_inputs(self):
        for text in [f"{ID}, {ID2}", f"{ID} {ID2}", f"{ID}\n{ID2}", f"<{ID}>, <{ID2}>"]:
            with self.subTest(text=text):
                batch = imp.parse_pasted(text)
                self.assertEqual([c.source_id for c in batch], [ID, ID2])
                self.assertEqual([c.name for c in batch], [f"emoji_{ID}", f"emoji_{ID2}"])
        self.assertEqual(imp.parse_pasted(str(ID), "wave")[0].name, "wave")
        mixed = imp.parse_pasted(f"{ID}, {URL}, <a:wave:{ID2}>")
        self.assertEqual([c.source_id for c in mixed], [ID, ID, ID2])
        for text in [f"{ID}, {ID2}", f"{ID}, {ID}"]:
            with self.assertRaisesRegex(ValueError, "one"):
                imp.parse_pasted(text, "wave")
        for text in ["1234", "1" * 26, "+" + str(ID), str(ID) + "abc",
                     "١" * 18, f"<<{ID}>>", f"<{ID}", f"{ID}>"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                imp.parse_pasted(text)
        self.assertTrue(imp.parse_csv(f"url,name\n{ID},wave\n".encode())[0].error)

    def test_reject_untrusted_or_malformed_inputs(self):
        for value in ["", "hello", "😀", URL.replace("https", "http"),
                      URL.replace("cdn.discordapp.com", "cdn.discordapp.com.evil.org"),
                      URL.replace("cdn.discordapp.com", "evil.org"),
                      URL.replace("/emojis/", "/attachments/"), URL + "/evil", URL + " junk",
                      URL.replace("cdn.discordapp.com", "user@cdn.discordapp.com"),
                      URL.replace("cdn.discordapp.com", "cdn.discordapp.com:443")]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                imp.parse_pasted(value)

    def test_csv_headers_rows_bom_and_blank_fallback(self):
        rows = imp.parse_csv(f"\ufeffurl,name\n{URL},\n{URL},my wave!\n".encode())
        self.assertEqual(rows[0].name, f"emoji_{ID}")
        self.assertEqual(rows[1].name, "my wave!")
        self.assertIn("row 2", rows[0].label.lower())
        for text in ["url\n", "url,name,other\n", "url,url\n", "URL,name\n", ""]:
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "header"):
                imp.parse_csv(text.encode())
        invalid = imp.parse_csv(f"url,name\nhttps://evil.org/x.png,bad\n{URL},ok,extra\n{URL},!!!\n,name\n".encode())
        self.assertEqual(len(invalid), 4)
        self.assertTrue(all(x.error for x in invalid))
        self.assertIn("row 3", invalid[1].label.lower())
        with self.assertRaises(ValueError):
            imp.parse_csv(b"url,name\n\xff")

    def test_submission_limits_and_deterministic_names(self):
        with self.assertRaises(ValueError):
            imp.parse_pasted(" ".join([URL] * 51))
        with self.assertRaises(ValueError):
            imp.parse_csv(b"url,name\n" + b" " * 65536)
        self.assertEqual(imp.safe_name("a", set()), "a_")
        self.assertEqual(imp.safe_name("My wave!", {"mywave"}), "Mywave_2")
        self.assertEqual(imp.safe_name("wave", {"wave", "wave_2"}), "wave_3")
        self.assertEqual(imp.safe_name("x" * 40, {"x" * 32}), "x" * 30 + "_2")
        with self.assertRaises(ValueError):
            imp.safe_name("!!!", set())


class ImportTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = imp.ImportStore(Path(self.tmp.name) / "imports.db")
        self.guild = Guild()
        self.download = patch.object(imp, "download", AsyncMock(return_value=(image_bytes(), False)))
        self.download.start()
        self.addCleanup(self.download.stop)
        self.pacing = patch.object(imp, "CREATE_PAUSE", 0)
        self.pacing.start()
        self.addCleanup(self.pacing.stop)

    async def plan(self, text=URL):
        return await imp.prepare(self.guild, imp.parse_pasted(text), self.store, None)

    async def run_import(self, items):
        return await imp.execute(self.guild, items, self.store, "test requester")

    async def test_preview_dedup_and_no_creation(self):
        items = await self.plan(f"{URL} {URL}")
        self.assertEqual([x.status for x in items], ["ready", "skip"])
        self.assertEqual(self.guild.calls, [])

    async def test_persistent_duplicates_deletion_and_guild_isolation(self):
        added = await self.run_import(await self.plan())
        self.assertEqual(added[0].status, "ok")
        self.store = imp.ImportStore(self.store.path)
        self.assertEqual((await self.plan())[0].status, "skip")
        self.guild.emojis.clear()
        self.assertEqual((await self.run_import(await self.plan()))[0].status, "ok")
        self.assertEqual(self.store.mappings(1)[ID], 9002)
        self.guild = Guild(gid=2)
        self.assertEqual((await self.plan())[0].status, "ready")

    async def test_existing_source_id_skips_without_name_matching(self):
        self.guild.emojis = [emoji(ID)]
        self.assertEqual((await self.plan())[0].status, "skip")
        self.guild.emojis = [emoji(777, f"emoji_{ID}")]
        item = (await self.plan())[0]
        self.assertEqual(item.status, "ready")
        self.assertEqual(item.name, f"emoji_{ID}_2")

    async def test_name_conflicts_and_changed_preview_name(self):
        self.guild.emojis = [emoji(777, "wave")]
        items = await self.plan(f"<:wave:{ID}> <:wave:{ID2}>")
        self.assertEqual([x.name for x in items], ["wave_2", "wave_3"])
        self.guild.emojis.append(emoji(778, "wave_2"))
        result = await self.run_import(items)
        self.assertEqual([x.status for x in result], ["skip", "ok"])
        self.assertEqual(self.guild.calls[0][0], "wave_3")

    async def test_separate_capacity_and_image_validation(self):
        self.guild.emoji_limit = 1
        self.guild.emojis = [emoji(777)]
        self.assertEqual((await self.plan())[0].status, "skip")
        with patch.object(imp, "download", AsyncMock(return_value=(image_bytes(True), True))):
            item = (await self.plan())[0]
            self.assertEqual(item.status, "ready")
            self.assertTrue(item.animated)
            result = await self.run_import([item])
            self.assertEqual(result[0].status, "ok")
            self.assertTrue(self.guild.emojis[-1].animated)
        for data in [b"not image", b"a" * (256 * 1024 + 1)]:
            with patch.object(imp, "download", AsyncMock(return_value=(data, False))):
                self.assertEqual((await self.plan(f"https://cdn.discordapp.com/emojis/{ID2}.png"))[0].status, "reject")

    async def test_capacity_changes_and_mapping_changes_on_confirmation(self):
        self.guild.emoji_limit = 1
        items = await self.plan()
        self.guild.emojis.append(emoji(777))
        self.assertEqual((await self.run_import(items))[0].status, "skip")
        self.guild.emojis.clear()
        items = await self.plan()
        self.guild.emojis.append(emoji(778))
        self.store.record(1, ID, 778)
        self.assertEqual((await self.run_import(items))[0].status, "skip")
        self.assertEqual(self.guild.calls, [])

    async def test_partial_failure_and_only_success_is_persisted(self):
        self.guild.errors = [RuntimeError("network failed"), None]
        results = await self.run_import(await self.plan(f"<:wave:{ID}> <:wave:{ID2}>"))
        self.assertEqual([x.status for x in results], ["fail", "ok"])
        self.assertEqual(self.store.mappings(1), {ID2: 9002})

    async def test_concurrent_stores_and_repeated_execution(self):
        items = await self.plan()
        with self.store.guard(1):
            other = imp.ImportStore(self.store.path)
            with self.assertRaisesRegex(RuntimeError, "progress"):
                await imp.execute(self.guild, items, other, "other")
        first = await self.run_import(items)
        second = await self.run_import(items)
        self.assertEqual([first[0].status, second[0].status], ["ok", "skip"])
        self.assertEqual(len(self.guild.calls), 1)

    async def test_deadline_no_calls_and_uncertain_timeout_stops(self):
        items = await self.plan(f"<:wave:{ID}> <:wave:{ID2}>")
        with patch.object(imp, "TIME_BUDGET", 0):
            result = await self.run_import(items)
        self.assertTrue(all(x.status == "skip" for x in result))
        self.assertEqual(self.guild.calls, [])
        self.guild.errors = [TimeoutError()]
        result = await self.run_import(items)
        self.assertEqual([x.status for x in result], ["fail", "skip"])
        self.assertIn("uncertain", result[0].detail)

    async def test_rate_limits_retry_short_and_stop_long(self):
        response = NS(status=429, reason="Too Many Requests")
        error = discord.HTTPException(response, "limited")
        error.retry_after = 0.001
        self.guild.errors = [error, None]
        self.assertEqual((await self.run_import(await self.plan()))[0].status, "ok")
        self.guild.emojis.clear()
        error.retry_after = 100
        self.guild.errors = [error]
        results = await self.run_import(await self.plan(f"<:wave:{ID}> <:wave:{ID2}>"))
        self.assertEqual([x.status for x in results], ["fail", "skip"])
        self.assertIn("rate", results[0].detail)

    async def test_ambiguous_transport_failure_stops_remaining_items(self):
        async def lost_response(**kwargs):
            self.guild.emojis.append(emoji(8000, kwargs["name"]))
            raise ConnectionResetError("response lost after remote commit")
        self.guild.create_custom_emoji = lost_response
        results = await self.run_import(await self.plan(f"<:wave:{ID}> <:next:{ID2}>"))
        self.assertEqual([x.status for x in results], ["fail", "skip"])
        self.assertIn("uncertain", results[0].detail)
        self.assertEqual(len(self.guild.emojis), 1)

    async def test_foreground_deadline_does_not_cancel_inflight_create_or_unlock(self):
        started, finish = asyncio.Event(), asyncio.Event()
        async def slow_create(**kwargs):
            started.set()
            await finish.wait()
            made = emoji(8000, kwargs["name"])
            self.guild.emojis.append(made)
            return made
        self.guild.create_custom_emoji = slow_create
        items = await self.plan(f"<:wave:{ID}> <:next:{ID2}>")
        late = []
        async def notify(results):
            late.extend(results)
        with patch.object(imp, "TIME_BUDGET", 0.02):
            results = await imp.execute(self.guild, items, self.store, "test", on_late_result=notify)
        self.assertTrue(started.is_set())
        self.assertEqual([x.status for x in results], ["pending", "skip"])
        with self.assertRaises(RuntimeError):
            with self.store.guard(1):
                pass
        finish.set()
        for _ in range(10):
            await asyncio.sleep(0)
        self.assertEqual(self.store.mappings(1), {ID: 8000})
        self.assertEqual(len(self.guild.emojis), 1)
        self.assertEqual([x.status for x in late], ["ok", "skip"])
        with self.store.guard(1):
            pass

    async def test_persistence_failure_identifies_created_id_and_stops(self):
        items = await self.plan(f"<:wave:{ID}> <:next:{ID2}>")
        with patch.object(self.store, "record", side_effect=OSError("disk full")):
            with self.assertLogs("utils.emoji_import", level="ERROR"):
                results = await self.run_import(items)
        self.assertEqual([x.status for x in results], ["ok", "skip"])
        self.assertIn("9001", results[0].detail)
        self.assertIn("could not be saved", results[0].detail)
        self.assertEqual(len(self.guild.calls), 1)
        self.assertEqual(self.store.mappings(1), {})

    async def test_cancelled_caller_does_not_start_a_rate_limit_retry(self):
        entered, release = asyncio.Event(), asyncio.Event()
        attempts = []
        async def limited_create(**kwargs):
            attempts.append(kwargs)
            entered.set()
            await release.wait()
            if len(attempts) == 1:
                raise discord.RateLimited(0)
            return emoji(8000, kwargs["name"])
        self.guild.create_custom_emoji = limited_create
        running = asyncio.create_task(self.run_import(await self.plan()))
        await entered.wait()
        running.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await running
        release.set()
        await asyncio.sleep(1.05)
        self.assertEqual(len(attempts), 1)


class DownloadTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_animation_ignores_markup_flag(self):
        with patch.object(imp, "_get", AsyncMock(side_effect=[image_bytes(True)])) as get:
            data, animated = await imp.download(None, imp.Candidate(ID, "wave", "test"))
        self.assertTrue(animated)
        self.assertTrue(data.startswith(b"GIF"))
        self.assertEqual(get.call_args.args[2], "gif")
        with patch.object(imp, "_get", AsyncMock(side_effect=[image_bytes(), image_bytes()])):
            _, animated = await imp.download(None, imp.Candidate(ID, "wave", "test"))
        self.assertFalse(animated)

    async def test_discord_read_timeout_preserves_sdk_global_rate_gate(self):
        from discord.http import HTTPClient, Route
        class Reply:
            def __init__(self, status, body):
                self.status, self.body = status, body
                self.reason = "test"
                self.headers = {"Via": "discord", "content-type": "application/json"}
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                return False
            async def text(self, encoding="utf-8"):
                return self.body
        replies = iter([Reply(429, '{"retry_after":0.02,"global":true}'), Reply(200, '{}')])
        http = HTTPClient(asyncio.get_running_loop())
        http._global_over = asyncio.Event()
        http._global_over.set()
        http._HTTPClient__session = NS(request=lambda *a, **kw: next(replies))
        with self.assertLogs("discord.http", level="WARNING"):
            with self.assertRaises(TimeoutError):
                async with asyncio.timeout(0.005):
                    await imp.discord_call(http.request(Route("GET", "/test")))
            await asyncio.sleep(0.04)
        self.assertTrue(http._global_over.is_set())

    async def test_cdn_bounded_read_and_redirects_disabled(self):
        class Reply:
            status = 200
            async def chunks(self, size):
                yield b"a" * size
                yield b"b" * imp.MAX_BYTES
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                return False
        response = Reply()
        response.content = NS(iter_chunked=response.chunks)
        session = NS(get=Mock(return_value=response))
        with self.assertRaisesRegex(ValueError, "256"):
            await imp._get(session, ID, "gif")
        self.assertFalse(session.get.call_args.kwargs["allow_redirects"])
        self.assertEqual(session.get.call_args.args[0], f"https://cdn.discordapp.com/emojis/{ID}.gif")
        response.status = 302
        self.assertIsNone(await imp._get(session, ID, "png"))
        response.status = 429
        with self.assertRaisesRegex(ValueError, "rate"):
            await imp._get(session, ID, "png")


class Response:
    def __init__(self):
        self.done, self.messages = False, []

    def is_done(self):
        return self.done

    async def defer(self, **kwargs):
        self.done = True
        self.messages.append(("defer", kwargs))

    async def send_message(self, content, **kwargs):
        self.done = True
        self.messages.append((content, kwargs))


class Followup:
    def __init__(self):
        self.messages = []

    async def send(self, content=None, **kwargs):
        self.messages.append((content, kwargs))
        return NS(edit=AsyncMock())


def member(uid, manage=True):
    return NS(id=uid, guild_permissions=NS(manage_expressions=manage))


class Channel:
    def __init__(self, guild, cid=10):
        self.id, self.guild = cid, guild
        self.message = NS(id=100, content=f"<:wave:{ID}>", embeds=[], reactions=[])
        self.denied = set()
        self.fetches = []

    def permissions_for(self, who):
        return NS(view_channel=who.id not in self.denied,
                  read_message_history=who.id not in self.denied, manage_threads=False)

    async def fetch_message(self, mid):
        self.fetches.append(mid)
        return self.message


class UIGuild(Guild):
    def __init__(self, gid=1):
        super().__init__(gid)
        self.members = {42: member(42), 43: member(43), 99: member(99)}

    async def fetch_member(self, uid):
        return self.members[uid]


def interaction(guild, channel, uid=42):
    return NS(guild=guild, guild_id=guild.id if guild else None,
              channel=channel, user=member(uid), response=Response(), followup=Followup(),
              edit_original_response=AsyncMock())


class InteractionTests(unittest.IsolatedAsyncioTestCase):
    # These exercise real command callbacks and view callbacks; only Discord IO is fake.
    async def asyncSetUp(self):
        await ImportTests.asyncSetUp(self)
        from commands.emoji_import import EmojiImport
        self.guild = UIGuild()
        self.channel = Channel(self.guild)
        self.channels = {10: self.channel}
        self.bot = NS(user=NS(id=99), fetch_channel=AsyncMock(side_effect=lambda cid: self.channels[cid]))
        self.cog = EmojiImport(self.bot, store=self.store)

    async def invoke(self, **kwargs):
        ctx = interaction(self.guild, self.channel)
        await self.cog.yoink.callback(self.cog, ctx, **kwargs)
        return ctx

    def view(self, ctx):
        return ctx.followup.messages[-1][1].get("view")

    async def click(self, view, label="Import", uid=42):
        ctx = interaction(self.guild, self.channel, uid)
        button = next(b for b in view.children if b.label == label)
        if await view.interaction_check(ctx):
            await button.callback(ctx)
        return ctx

    async def test_yoink_preview_then_confirm_and_repeated_click(self):
        ctx = await self.invoke(emojis=URL)
        view = self.view(ctx)
        self.assertIsNotNone(view)
        self.assertEqual(self.guild.calls, [])
        self.assertTrue(ctx.response.is_done())
        self.assertTrue(ctx.followup.messages[-1][1]["ephemeral"])
        result = await self.click(view)
        self.assertEqual(len(self.guild.calls), 1)
        self.assertIn("1 added", result.followup.messages[-1][0])
        await self.click(view)
        self.assertEqual(len(self.guild.calls), 1)

    async def test_raw_id_batch_uses_existing_preview_animation_and_duplicate_mapping(self):
        with patch.object(imp, "download", AsyncMock(return_value=(image_bytes(True), True))):
            ctx = await self.invoke(emojis=f"{ID}, {ID2}, {ID}")
        view = self.view(ctx)
        self.assertIsNotNone(view)
        self.assertEqual([item.status for item in view.items], ["ready", "ready", "skip"])
        self.assertEqual(self.guild.calls, [])
        await self.click(view)
        self.assertEqual(len(self.guild.calls), 2)
        self.assertTrue(all(e.animated for e in self.guild.emojis))
        self.assertEqual(set(self.store.mappings(self.guild.id)), {ID, ID2})
        ctx = await self.invoke(emojis=f"{ID}, {ID2}")
        self.assertIsNone(self.view(ctx))
        self.assertIn("2 skipped", ctx.followup.messages[-1][0])

    async def test_cancel_timeout_and_noninitiator(self):
        ctx = await self.invoke(emojis=URL)
        view = self.view(ctx)
        other = await self.click(view, uid=43)
        self.assertIn("initiated", other.response.messages[-1][0])
        self.assertEqual(self.guild.calls, [])
        await self.click(view, "Cancel")
        await self.click(view)
        self.assertEqual(self.guild.calls, [])
        timed = self.view(await self.invoke(emojis=URL))
        await timed.on_timeout()
        await self.click(timed)
        self.assertEqual(self.guild.calls, [])
        self.assertTrue(all(b.disabled for b in timed.children))

    async def test_message_mode_legacy_and_channel_option(self):
        ctx = interaction(self.guild, self.channel)
        await self.cog.importemoji.callback(self.cog, ctx, "100", self.channel)
        self.assertIsNotNone(self.view(ctx))
        self.assertEqual(self.channel.fetches, [100])
        ctx = await self.invoke(message="https://discord.com/channels/1/10/100")
        self.assertIsNotNone(self.view(ctx))
        other = Channel(self.guild, 11)
        self.channels[11] = other
        ctx = await self.invoke(message="100", channel=other)
        self.assertEqual(other.fetches, [100])
        self.assertIsNotNone(self.view(ctx))

    async def test_message_extraction_body_embeds_footer_author_reactions(self):
        from commands.emoji_import import extract_emojis
        embed = discord.Embed(title=f"<:title:{ID2}>", description=f"<:desc:{ID2 + 1}>")
        embed.add_field(name=f"<:field:{ID2 + 2}>", value=f"<a:value:{ID2 + 3}>")
        embed.set_footer(text=f"<:foot:{ID2 + 4}>")
        embed.set_author(name=f"<:author:{ID2 + 5}>")
        self.channel.message.embeds = [embed]
        self.channel.message.reactions = [NS(emoji=discord.PartialEmoji(name="react", id=ID2 + 6)), NS(emoji="😀")]
        extracted = extract_emojis(self.channel.message)
        self.assertEqual({c.source_id for c in extracted}, set(range(ID, ID + 8)))

    async def test_requester_bot_and_source_channel_permissions(self):
        for uid in [42, 99]:
            self.guild.members[uid].guild_permissions.manage_expressions = False
            ctx = await self.invoke(emojis=URL)
            self.assertIsNone(self.view(ctx))
            self.assertIn("Manage Expressions", ctx.followup.messages[-1][0])
            self.guild.members[uid].guild_permissions.manage_expressions = True
            self.channel.denied = {uid}
            ctx = await self.invoke(message="100")
            self.assertIsNone(self.view(ctx))
            self.assertEqual(self.channel.fetches, [])
            self.channel.denied.clear()
        ctx = await self.invoke(emojis=URL)
        self.guild.members[42].guild_permissions.manage_expressions = False
        result = await self.click(self.view(ctx))
        self.assertIn("Manage Expressions", result.followup.messages[-1][0])
        self.assertEqual(self.guild.calls, [])

    async def test_cross_guild_source_requires_source_membership_and_link_matches(self):
        source = UIGuild(gid=2)
        self.channel.guild = source
        source.members[42].guild_permissions.manage_expressions = False
        ctx = await self.invoke(message="https://discord.com/channels/2/10/100")
        self.assertIsNotNone(self.view(ctx))
        ctx = await self.invoke(message="https://discord.com/channels/1/10/100")
        self.assertIsNone(self.view(ctx))
        del source.members[42]
        ctx = await self.invoke(message="https://discord.com/channels/2/10/100")
        self.assertIsNone(self.view(ctx))

    async def test_source_access_is_rechecked_on_confirm(self):
        ctx = await self.invoke(message="100")
        self.channel.denied.add(42)
        result = await self.click(self.view(ctx))
        self.assertEqual(self.guild.calls, [])
        self.assertIn("source", result.followup.messages[-1][0].lower())

    async def test_csv_and_invalid_modes_complete_deferred_response(self):
        attachment = NS(size=100, read=AsyncMock(return_value=f"url,name\n{URL},\nhttps://evil.org/x.png,bad\n".encode()))
        ctx = await self.invoke(csv=attachment)
        view = self.view(ctx)
        self.assertIsNotNone(view)
        self.assertIn("CSV row 3", ctx.followup.messages[-1][0])
        self.assertIn("reject", ctx.followup.messages[-1][0])
        for options in [{}, {"emojis": URL, "message": "100"}, {"emojis": URL, "channel": self.channel}]:
            ctx = await self.invoke(**options)
            self.assertTrue(ctx.response.is_done())
            self.assertIsNone(self.view(ctx))
            self.assertTrue(ctx.followup.messages[-1][0])

    async def test_large_report_keeps_all_items(self):
        from commands.emoji_import import report_payload
        items = [imp.Item(imp.Candidate(ID + n, "wave", f"CSV row {n + 2}"), "reject", "bad " * 80) for n in range(50)]
        payload = report_payload(items, preview=True)
        self.assertLess(len(payload["content"]), 2000)
        text = payload["file"].fp.read().decode()
        self.assertIn("CSV row 51", text)
        payload["file"].close()

    async def test_unexpected_button_failure_and_command_failure_reported(self):
        ctx = await self.invoke(emojis=URL)
        with patch("commands.emoji_import.execute", AsyncMock(side_effect=RuntimeError("boom"))):
            result = await self.click(self.view(ctx))
        self.assertTrue(result.followup.messages[-1][0])
        self.bot.fetch_channel.side_effect = RuntimeError("offline")
        ctx = await self.invoke(message="100")
        self.assertTrue(ctx.followup.messages[-1][0])
        self.assertIsNone(self.view(ctx))

    async def test_simultaneous_confirmation_and_busy_import(self):
        ctx = await self.invoke(emojis=URL)
        view = self.view(ctx)
        await asyncio.gather(self.click(view), self.click(view))
        self.assertEqual(len(self.guild.calls), 1)
        self.guild.emojis.clear()
        ctx = await self.invoke(emojis=f"<:next:{ID2}>")
        with self.store.guard(1):
            result = await self.click(self.view(ctx))
        self.assertIn("progress", result.followup.messages[-1][0])
        self.assertEqual(len(self.guild.calls), 1)

    async def test_private_thread_membership_and_bot_permission_recheck(self):
        thread = Mock(spec=discord.Thread)
        thread.id, thread.guild = 12, self.guild
        thread.is_private.return_value = True
        thread.permissions_for.return_value = NS(view_channel=True, read_message_history=True, manage_threads=False)
        thread.fetch_member = AsyncMock(side_effect=discord.NotFound(NS(status=404, reason="missing"), "missing"))
        thread.fetch_message = AsyncMock(return_value=self.channel.message)
        self.channels[12] = thread
        ctx = await self.invoke(message="100", channel=thread)
        self.assertIsNone(self.view(ctx))
        self.assertIn("private source thread", ctx.followup.messages[-1][0])
        thread.fetch_member.side_effect = None
        ctx = await self.invoke(message="100", channel=thread)
        self.assertIsNotNone(self.view(ctx))
        self.guild.members[99].guild_permissions.manage_expressions = False
        result = await self.click(self.view(ctx))
        self.assertIn("Manage Expressions", result.followup.messages[-1][0])
        self.assertEqual(self.guild.calls, [])

    async def test_all_rejected_has_no_controls_dm_and_empty_message(self):
        attachment = NS(size=10, read=AsyncMock(return_value=b"url,name\nhttps://evil.org/a.png,no\n"))
        ctx = await self.invoke(csv=attachment)
        self.assertIsNone(self.view(ctx))
        self.assertIn("1 rejected", ctx.followup.messages[-1][0])
        ctx = interaction(None, self.channel)
        await self.cog.yoink.callback(self.cog, ctx, emojis=URL)
        self.assertIn("server", ctx.followup.messages[-1][0])
        self.channel.message.content = "😀"
        ctx = await self.invoke(message="100")
        self.assertIn("No custom emoji", ctx.followup.messages[-1][0])

    async def test_error_handler_before_and_after_deferral(self):
        for deferred in [False, True]:
            ctx = interaction(self.guild, self.channel)
            if deferred:
                await ctx.response.defer(ephemeral=True)
            await self.cog.cog_app_command_error(ctx, discord.app_commands.MissingPermissions(["manage_expressions"]))
            messages = ctx.followup.messages if deferred else ctx.response.messages
            self.assertIn("Manage Expressions", messages[-1][0])
