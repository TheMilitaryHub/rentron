"""Administrator-only, read-only guild configuration export."""

import asyncio
import io
import logging
import os
from datetime import datetime, timezone

import discord
from discord import app_commands
from discord.ext import commands

from utils.server_config_export import ExportTooLarge, fetch_server_config, serialize_export


logger = logging.getLogger(__name__)


class ServerExport(commands.Cog):
    @app_commands.command(name="server_export", description="Download a JSON inventory of this server's configuration")
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def server_export(self, interaction: discord.Interaction) -> None:
        member = interaction.user
        if (
            interaction.guild is None
            or not isinstance(member, discord.Member)
            or not member.guild_permissions.administrator
        ):
            await interaction.response.send_message("Only server administrators can export configuration.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            inventory = await asyncio.to_thread(
                fetch_server_config,
                str(interaction.guild.id),
                os.getenv("DISCORD_BOT_TOKEN", ""),
            )
            data = serialize_export(inventory, max_bytes=getattr(interaction, "filesize_limit", 8 * 1024 * 1024))
        except ExportTooLarge:
            await interaction.followup.send("The server configuration is too large for a Discord attachment.", ephemeral=True)
            return
        except Exception as exc:
            logger.error("Server export failed for guild %s: %s", interaction.guild.id, type(exc).__name__)
            await interaction.followup.send("The server export failed. Check the bot logs.", ephemeral=True)
            return

        filename = f"server_config_{interaction.guild.id}_{datetime.now(timezone.utc):%Y%m%d_%H%M%S}.json"
        try:
            await interaction.followup.send(
                content="Current server configuration inventory. Keep this file private; it includes channel and role permissions.",
                file=discord.File(io.BytesIO(data), filename=filename),
                ephemeral=True,
            )
        except discord.HTTPException as exc:
            logger.error("Server export upload failed for guild %s: HTTP %s", interaction.guild.id, exc.status)
            await interaction.followup.send("Discord rejected the export attachment. Check the bot logs.", ephemeral=True)

    @server_export.error
    async def server_export_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        if isinstance(error, app_commands.MissingPermissions):
            if not interaction.response.is_done():
                await interaction.response.send_message("Only server administrators can export configuration.", ephemeral=True)
            return
        logger.error("Server export command failed: %s", type(error).__name__)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ServerExport())
