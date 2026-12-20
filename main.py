import os
import sqlite3
from datetime import date

import discord
from discord import app_commands
from discord.ext import commands

TOKEN = os.environ["DISCORD_TOKEN"]

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)

db = sqlite3.connect("triton_ep.db")
db.execute("""
CREATE TABLE IF NOT EXISTS ep (
    user_id INTEGER PRIMARY KEY,
    total INTEGER NOT NULL DEFAULT 0,
    weekly INTEGER NOT NULL DEFAULT 0,
    week TEXT NOT NULL
)
""")
db.commit()


def current_week():
    return date.today().strftime("%G-W%V")


def add_ep(user_id: int, amount: int):
    week = current_week()
    db.execute("""
        INSERT INTO ep (user_id, total, weekly, week)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            total = ep.total + excluded.total,
            weekly = CASE
                WHEN ep.week != excluded.week THEN excluded.weekly
                ELSE ep.weekly + excluded.weekly
            END,
            week = excluded.week
    """, (user_id, amount, amount, week))
    db.commit()


def get_ep(user_id: int):
    row = db.execute(
        "SELECT total, weekly, week FROM ep WHERE user_id = ?",
        (user_id,)
    ).fetchone()
    if row is None:
        return 0, 0
    total, weekly, saved_week = row
    if saved_week != current_week():
        weekly = 0
    return total, weekly


@bot.event
async def on_ready():
    await bot.tree.sync()
    print(f"TRITON EP BOT ONLINE: {bot.user}")


@bot.tree.command(name="addpoints", description="Add EP to a server member")
@app_commands.checks.has_permissions(manage_guild=True)
@app_commands.describe(member="Member receiving EP", amount="EP to add")
async def addpoints(
    interaction: discord.Interaction,
    member: discord.Member,
    amount: app_commands.Range[int, 1, 100000]
):
    add_ep(member.id, amount)
    total, weekly = get_ep(member.id)
    await interaction.response.send_message(
        f"Added **{amount} EP** to {member.mention}.\n"
        f"**Total EP:** {total}\n**Weekly EP:** {weekly}"
    )


@bot.tree.command(name="profile", description="View a member's EP profile")
@app_commands.describe(member="Member to check (leave blank for yourself)")
async def profile(
    interaction: discord.Interaction,
    member: discord.Member | None = None
):
    member = member or interaction.user
    total, weekly = get_ep(member.id)
    await interaction.response.send_message(
        f"**{member.display_name}'s EP Profile**\n"
        f"**Total EP:** {total}\n**Weekly EP:** {weekly}"
    )


@bot.tree.command(name="leaderboard", description="Show the top 10 EP members")
async def leaderboard(interaction: discord.Interaction):
    week = current_week()
    rows = db.execute("""
        SELECT user_id, total,
               CASE WHEN week = ? THEN weekly ELSE 0 END
        FROM ep ORDER BY total DESC LIMIT 10
    """, (week,)).fetchall()

    if not rows:
        await interaction.response.send_message("No EP has been recorded yet.")
        return

    lines = []
    for position, (user_id, total, weekly) in enumerate(rows, start=1):
        member = interaction.guild.get_member(user_id) if interaction.guild else None
        name = member.display_name if member else f"User {user_id}"
        lines.append(
            f"**{position}. {name}** — {total} Total EP | {weekly} Weekly EP"
        )

    await interaction.response.send_message(
        "🏆 **TRITON EP LEADERBOARD**\n\n" + "\n".join(lines)
    )


@bot.tree.error
async def on_app_command_error(
    interaction: discord.Interaction,
    error: app_commands.AppCommandError
):
    if isinstance(error, app_commands.MissingPermissions):
        message = "You need the Manage Server permission to use that command."
    else:
        message = "Something went wrong. Check the bot logs and try again."

    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


bot.run(TOKEN)
