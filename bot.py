import os
import json
import time
import asyncio
import traceback
from typing import Optional

import discord
from discord.ext import commands
from discord import app_commands
from dotenv import load_dotenv

load_dotenv()

# =========================
# CONFIG
# =========================

OWNER_IDS = [
    286118570214031371,
    453563881164505099
]

GUILD_ID = 1417106737185685619
CONFIG_FILE = "voice_config.json"

DEFAULT_HOME_CHANNELS = {
    1: 1480710766146486472,
    2: 1480710585187438742,
    3: 1417106738087460994,
    4: 1417106738087460995,
    5: 1417106738087460996,
    6: 1417106738087460998,
    7: 1478797169132830914,
    8: 1478797343250841741,
    9: 1478797484552884470,
    10: 0,
    11: 0,
    12: 0,
    13: 0,
    14: 0,
    15: 0,
    16: 0,
    17: 0,
    18: 0,
    19: 0,
    20: 0,
}

BOT_TOKENS = {
    1: os.getenv("BOT_TOKEN_1"),
    2: os.getenv("BOT_TOKEN_2"),
    3: os.getenv("BOT_TOKEN_3"),
    4: os.getenv("BOT_TOKEN_4"),
    5: os.getenv("BOT_TOKEN_5"),
    6: os.getenv("BOT_TOKEN_6"),
    7: os.getenv("BOT_TOKEN_7"),
    8: os.getenv("BOT_TOKEN_8"),
    9: os.getenv("BOT_TOKEN_9"),
    10: os.getenv("BOT_TOKEN_10"),
    11: os.getenv("BOT_TOKEN_11"),
    12: os.getenv("BOT_TOKEN_12"),
    13: os.getenv("BOT_TOKEN_13"),
    14: os.getenv("BOT_TOKEN_14"),
    15: os.getenv("BOT_TOKEN_15"),
    16: os.getenv("BOT_TOKEN_16"),
    17: os.getenv("BOT_TOKEN_17"),
    18: os.getenv("BOT_TOKEN_18"),
    19: os.getenv("BOT_TOKEN_19"),
    20: os.getenv("BOT_TOKEN_20"),
}

CONTROL_BOT_TOKEN = os.getenv("CONTROL_BOT_TOKEN")
LOG_CHANNEL_ID = int(os.getenv("LOG_CHANNEL_ID", "0"))

VOICE_CHECK_INTERVAL = 8
REJOIN_DELAY = 2
RESTART_DELAY = 8

# =========================
# CONFIG SAVE/LOAD
# =========================

def build_default_config():
    return {
        "home_channels": DEFAULT_HOME_CHANNELS.copy(),
        "lock_home": {str(i): (i <= 9) for i in range(1, 21)},
        "muted": {str(i): False for i in range(1, 21)},
        "deafened": {str(i): False for i in range(1, 21)}
    }

def save_config(data: dict):
    serializable = {
        "home_channels": {str(k): v for k, v in data["home_channels"].items()},
        "lock_home": data["lock_home"],
        "muted": data["muted"],
        "deafened": data["deafened"],
    }
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(serializable, f, indent=2)

def load_config():
    if not os.path.exists(CONFIG_FILE):
        save_config(build_default_config())

    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    default = build_default_config()

    data.setdefault("home_channels", {})
    data.setdefault("lock_home", {})
    data.setdefault("muted", {})
    data.setdefault("deafened", {})

    for i in range(1, 21):
        data["home_channels"].setdefault(str(i), default["home_channels"][i])
        data["lock_home"].setdefault(str(i), default["lock_home"][str(i)])
        data["muted"].setdefault(str(i), False)
        data["deafened"].setdefault(str(i), False)

    data["home_channels"] = {int(k): v for k, v in data["home_channels"].items()}
    save_config(data)
    return data

CONFIG = load_config()

# =========================
# INTENTS
# =========================

intents = discord.Intents.default()
intents.guilds = True
intents.voice_states = True
intents.members = True
intents.message_content = True

# =========================
# HELPERS
# =========================

def owner_only_user(user: discord.abc.User) -> bool:
    return user.id in OWNER_IDS

def format_uptime(seconds: float) -> str:
    seconds = int(seconds)
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    return f"{d}d {h}h {m}m {s}s"

async def send_log(text: str):
    if not LOG_CHANNEL_ID:
        return
    guild = control_bot.get_guild(GUILD_ID)
    if not guild:
        return
    channel = guild.get_channel(LOG_CHANNEL_ID)
    if channel:
        try:
            await channel.send(text)
        except Exception:
            pass

# =========================
# VOICE BOT
# =========================

class VoiceBot(commands.Bot):
    def __init__(self, bot_number: int):
        super().__init__(command_prefix="!", intents=intents)
        self.bot_number = bot_number
        self.guard_task: Optional[asyncio.Task] = None
        self.started_at = time.time()

    @property
    def home_channel_id(self) -> int:
        return CONFIG["home_channels"][self.bot_number]

    @property
    def locked_to_home(self) -> bool:
        return CONFIG["lock_home"][str(self.bot_number)]

    @locked_to_home.setter
    def locked_to_home(self, value: bool):
        CONFIG["lock_home"][str(self.bot_number)] = value
        save_config(CONFIG)

    @property
    def self_muted(self) -> bool:
        return CONFIG["muted"][str(self.bot_number)]

    @self_muted.setter
    def self_muted(self, value: bool):
        CONFIG["muted"][str(self.bot_number)] = value
        save_config(CONFIG)

    @property
    def self_deafened(self) -> bool:
        return CONFIG["deafened"][str(self.bot_number)]

    @self_deafened.setter
    def self_deafened(self, value: bool):
        CONFIG["deafened"][str(self.bot_number)] = value
        save_config(CONFIG)

    async def setup_hook(self):
        if self.guard_task is None:
            self.guard_task = asyncio.create_task(self.voice_guard_loop())

    async def on_ready(self):
        self.started_at = time.time()
        print(f"✅ Bot {self.bot_number} ready: {self.user}")
        await self.ensure_voice_state()

    async def get_guild_obj(self) -> Optional[discord.Guild]:
        return self.get_guild(GUILD_ID)

    async def get_home_channel(self) -> Optional[discord.VoiceChannel]:
        if not self.home_channel_id:
            return None
        guild = await self.get_guild_obj()
        if guild is None:
            return None
        channel = guild.get_channel(self.home_channel_id)
        if isinstance(channel, discord.VoiceChannel):
            return channel
        return None

    async def apply_voice_flags(self):
        guild = await self.get_guild_obj()
        if guild and guild.me:
            try:
                await guild.me.edit(mute=self.self_muted, deafen=self.self_deafened)
            except Exception:
                pass

    async def ensure_voice_state(self):
        if not self.locked_to_home:
            return

        channel = await self.get_home_channel()
        if channel is None:
            return

        try:
            if self.voice_clients:
                vc = self.voice_clients[0]
                if vc.channel.id != channel.id:
                    await vc.move_to(channel)
                    await send_log(f"🔁 Bot {self.bot_number} رجع إلى {channel.mention}")
                await self.apply_voice_flags()
            else:
                await channel.connect(reconnect=True, timeout=30)
                await self.apply_voice_flags()
                await send_log(f"🎤 Bot {self.bot_number} دخل {channel.mention}")
        except Exception as e:
            print(f"⚠️ Bot {self.bot_number} ensure error: {e}")

    async def on_voice_state_update(self, member, before, after):
        if not self.user or member.id != self.user.id:
            return

        if not self.locked_to_home:
            return

        home = await self.get_home_channel()
        if home is None:
            return

        if after.channel is None:
            await asyncio.sleep(REJOIN_DELAY)
            await self.ensure_voice_state()
            return

        if after.channel.id != home.id:
            await asyncio.sleep(REJOIN_DELAY)
            await self.ensure_voice_state()

    async def voice_guard_loop(self):
        await self.wait_until_ready()
        while not self.is_closed():
            try:
                await self.ensure_voice_state()
            except Exception as e:
                print(f"⚠️ Bot {self.bot_number} guard error: {e}")
            await asyncio.sleep(VOICE_CHECK_INTERVAL)

    async def manual_move(self, channel: discord.VoiceChannel):
        self.locked_to_home = False
        if self.voice_clients:
            await self.voice_clients[0].move_to(channel)
        else:
            await channel.connect(reconnect=True, timeout=30)
        await self.apply_voice_flags()
        await send_log(f"➡️ Bot {self.bot_number} اننقل إلى {channel.mention}")

    async def manual_leave(self):
        self.locked_to_home = False
        if self.voice_clients:
            await self.voice_clients[0].disconnect(force=True)
            await send_log(f"⛔ Bot {self.bot_number} خرج من الروم")

    async def return_home(self):
        if not self.home_channel_id:
            return
        self.locked_to_home = True
        await self.ensure_voice_state()

    async def set_self_mute(self, state: bool):
        self.self_muted = state
        await self.apply_voice_flags()

    async def set_self_deafen(self, state: bool):
        self.self_deafened = state
        await self.apply_voice_flags()

    def set_home_channel(self, channel_id: int):
        CONFIG["home_channels"][self.bot_number] = channel_id
        save_config(CONFIG)

# =========================
# REGISTRY
# =========================

voice_bots = {i: VoiceBot(i) for i in range(1, 21)}

def get_voice_bot(bot_number: int) -> Optional[VoiceBot]:
    return voice_bots.get(bot_number)

selected_bot_by_user = {}

def build_status_embed(selected_bot_number: Optional[int] = None) -> discord.Embed:
    lines = []

    for bot_number, bot_instance in voice_bots.items():
        room = "Off"
        if bot_instance.voice_clients:
            room = bot_instance.voice_clients[0].channel.name[:18]

        home_text = str(bot_instance.home_channel_id) if bot_instance.home_channel_id else "None"
        uptime = format_uptime(time.time() - bot_instance.started_at)
        marker = "⬅️ " if selected_bot_number == bot_number else ""

        lines.append(
            f"{marker}B{bot_number} | R:{room} | H:{home_text} | "
            f"L:{'On' if bot_instance.locked_to_home else 'Off'} | "
            f"M:{'On' if bot_instance.self_muted else 'Off'} | "
            f"D:{'On' if bot_instance.self_deafened else 'Off'} | "
            f"U:{uptime}"
        )

    description = "\n".join(lines)
    if len(description) > 3800:
        description = description[:3800] + "\n..."

    embed = discord.Embed(
        title="🎛️ Voice Control Panel",
        description=description,
        color=discord.Color.blurple()
    )
    embed.set_footer(text=f"Selected Bot: {selected_bot_number or 'None'}")
    return embed

# =========================
# MODAL
# =========================

class SetHomeModal(discord.ui.Modal, title="Set Home Channel ID"):
    channel_id = discord.ui.TextInput(
        label="Voice Channel ID",
        placeholder="اكتب آيدي الروم الصوتية هنا",
        required=True,
        max_length=30
    )

    async def on_submit(self, interaction: discord.Interaction):
        if not owner_only_user(interaction.user):
            await interaction.response.send_message("❌ غير مسموح.", ephemeral=True)
            return

        bot_number = selected_bot_by_user.get(interaction.user.id)
        if not bot_number:
            await interaction.response.send_message("❌ اختر بوت أولًا من القائمة.", ephemeral=True)
            return

        bot_instance = get_voice_bot(bot_number)
        if not bot_instance:
            await interaction.response.send_message("❌ البوت غير موجود.", ephemeral=True)
            return

        try:
            channel_id = int(str(self.channel_id.value).strip())
        except ValueError:
            await interaction.response.send_message("❌ آيدي غير صحيح.", ephemeral=True)
            return

        guild = control_bot.get_guild(GUILD_ID)
        if guild is None:
            await interaction.response.send_message("❌ ما لقيت السيرفر.", ephemeral=True)
            return

        channel = guild.get_channel(channel_id)
        if not isinstance(channel, discord.VoiceChannel):
            await interaction.response.send_message("❌ هذا الآيدي ليس لروم صوتية.", ephemeral=True)
            return

        bot_instance.set_home_channel(channel.id)
        bot_instance.locked_to_home = True
        await bot_instance.return_home()

        await interaction.response.send_message(
            f"✅ تم حفظ الروم الأساسية لـ Bot {bot_number}: {channel.mention}",
            ephemeral=True
        )

# =========================
# PANEL UI
# =========================

class BotSelect(discord.ui.Select):
    def __init__(self):
        options = [discord.SelectOption(label=f"Bot {i}", value=str(i)) for i in range(1, 21)]
        super().__init__(
            placeholder="اختر البوت",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="panel_select_bot",
            row=0
        )

    async def callback(self, interaction: discord.Interaction):
        if not owner_only_user(interaction.user):
            await interaction.response.send_message("❌ غير مسموح.", ephemeral=True)
            return

        bot_number = int(self.values[0])
        selected_bot_by_user[interaction.user.id] = bot_number
        await interaction.response.edit_message(
            embed=build_status_embed(bot_number),
            view=VCPanelView()
        )

class VCPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(BotSelect())

    def get_selected_bot(self, user_id: int):
        bot_number = selected_bot_by_user.get(user_id)
        if not bot_number:
            return None, None
        return bot_number, get_voice_bot(bot_number)

    async def _update(self, interaction: discord.Interaction):
        selected = selected_bot_by_user.get(interaction.user.id)
        await interaction.response.edit_message(
            embed=build_status_embed(selected),
            view=VCPanelView()
        )

    @discord.ui.button(label="Refresh", style=discord.ButtonStyle.primary, row=1, custom_id="panel_refresh")
    async def refresh_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not owner_only_user(interaction.user):
            await interaction.response.send_message("❌ غير مسموح.", ephemeral=True)
            return
        await self._update(interaction)

    @discord.ui.button(label="Set Home ID", style=discord.ButtonStyle.success, row=1, custom_id="panel_set_home_id")
    async def set_home_id_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not owner_only_user(interaction.user):
            await interaction.response.send_message("❌ غير مسموح.", ephemeral=True)
            return

        _, bot_instance = self.get_selected_bot(interaction.user.id)
        if not bot_instance:
            await interaction.response.send_message("❌ اختر بوت أولًا.", ephemeral=True)
            return

        await interaction.response.send_modal(SetHomeModal())

    @discord.ui.button(label="Return", style=discord.ButtonStyle.success, row=1, custom_id="panel_return")
    async def return_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        _, bot_instance = self.get_selected_bot(interaction.user.id)
        if not bot_instance:
            await interaction.response.send_message("❌ اختر بوت أولًا.", ephemeral=True)
            return
        await bot_instance.return_home()
        await self._update(interaction)

    @discord.ui.button(label="Leave", style=discord.ButtonStyle.danger, row=1, custom_id="panel_leave")
    async def leave_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        _, bot_instance = self.get_selected_bot(interaction.user.id)
        if not bot_instance:
            await interaction.response.send_message("❌ اختر بوت أولًا.", ephemeral=True)
            return
        await bot_instance.manual_leave()
        await self._update(interaction)

    @discord.ui.button(label="Lock On", style=discord.ButtonStyle.secondary, row=2, custom_id="panel_lock_on")
    async def lock_on_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        _, bot_instance = self.get_selected_bot(interaction.user.id)
        if not bot_instance:
            await interaction.response.send_message("❌ اختر بوت أولًا.", ephemeral=True)
            return
        bot_instance.locked_to_home = True
        await self._update(interaction)

    @discord.ui.button(label="Lock Off", style=discord.ButtonStyle.secondary, row=2, custom_id="panel_lock_off")
    async def lock_off_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        _, bot_instance = self.get_selected_bot(interaction.user.id)
        if not bot_instance:
            await interaction.response.send_message("❌ اختر بوت أولًا.", ephemeral=True)
            return
        bot_instance.locked_to_home = False
        await self._update(interaction)

    @discord.ui.button(label="Mute On", style=discord.ButtonStyle.secondary, row=2, custom_id="panel_mute_on")
    async def mute_on_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        _, bot_instance = self.get_selected_bot(interaction.user.id)
        if not bot_instance:
            await interaction.response.send_message("❌ اختر بوت أولًا.", ephemeral=True)
            return
        await bot_instance.set_self_mute(True)
        await self._update(interaction)

    @discord.ui.button(label="Mute Off", style=discord.ButtonStyle.secondary, row=2, custom_id="panel_mute_off")
    async def mute_off_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        _, bot_instance = self.get_selected_bot(interaction.user.id)
        if not bot_instance:
            await interaction.response.send_message("❌ اختر بوت أولًا.", ephemeral=True)
            return
        await bot_instance.set_self_mute(False)
        await self._update(interaction)

    @discord.ui.button(label="Deafen On", style=discord.ButtonStyle.danger, row=3, custom_id="panel_deafen_on")
    async def deafen_on_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        _, bot_instance = self.get_selected_bot(interaction.user.id)
        if not bot_instance:
            await interaction.response.send_message("❌ اختر بوت أولًا.", ephemeral=True)
            return
        await bot_instance.set_self_deafen(True)
        await self._update(interaction)

    @discord.ui.button(label="Deafen Off", style=discord.ButtonStyle.danger, row=3, custom_id="panel_deafen_off")
    async def deafen_off_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        _, bot_instance = self.get_selected_bot(interaction.user.id)
        if not bot_instance:
            await interaction.response.send_message("❌ اختر بوت أولًا.", ephemeral=True)
            return
        await bot_instance.set_self_deafen(False)
        await self._update(interaction)

    @discord.ui.button(label="Return All", style=discord.ButtonStyle.success, row=4, custom_id="panel_return_all")
    async def return_all_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        for bot_instance in voice_bots.values():
            try:
                await bot_instance.return_home()
            except Exception:
                pass
        await self._update(interaction)

    @discord.ui.button(label="Mute All", style=discord.ButtonStyle.primary, row=4, custom_id="panel_mute_all")
    async def mute_all_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        for bot_instance in voice_bots.values():
            try:
                await bot_instance.set_self_mute(True)
            except Exception:
                pass
        await self._update(interaction)

    @discord.ui.button(label="Unmute All", style=discord.ButtonStyle.primary, row=4, custom_id="panel_unmute_all")
    async def unmute_all_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        for bot_instance in voice_bots.values():
            try:
                await bot_instance.set_self_mute(False)
            except Exception:
                pass
        await self._update(interaction)

    async def on_error(self, interaction: discord.Interaction, error: Exception, item):
        print("VCPanelView error:", error)
        traceback.print_exc()
        try:
            if interaction.response.is_done():
                await interaction.followup.send("❌ صار خطأ داخل اللوحة.", ephemeral=True)
            else:
                await interaction.response.send_message("❌ صار خطأ داخل اللوحة.", ephemeral=True)
        except Exception:
            pass

# =========================
# CONTROL BOT
# =========================

class ControlBot(commands.Bot):
    async def on_ready(self):
        print(f"✅ Control bot ready: {self.user}")
        self.add_view(VCPanelView())

        try:
            guild_obj = discord.Object(id=GUILD_ID)
            self.tree.copy_global_to(guild=guild_obj)
            synced = await self.tree.sync(guild=guild_obj)
            print(f"✅ Synced {len(synced)} commands")
            for cmd in synced:
                print(f"/{cmd.name}")
        except Exception as e:
            print(f"❌ Sync error: {e}")

control_bot = ControlBot(command_prefix="!", intents=intents)

@control_bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    print("App command error:", error)
    traceback.print_exc()
    try:
        if interaction.response.is_done():
            await interaction.followup.send("❌ صار خطأ أثناء تنفيذ الأمر.", ephemeral=True)
        else:
            await interaction.response.send_message("❌ صار خطأ أثناء تنفيذ الأمر.", ephemeral=True)
    except Exception:
        pass

# =========================
# COMMANDS
# =========================

BOT_CHOICES = [app_commands.Choice(name=f"Bot {i}", value=i) for i in range(1, 21)]

@control_bot.tree.command(name="vcpanel", description="لوحة تحكم كاملة لبوتات الصوت")
async def vcpanel(interaction: discord.Interaction):
    try:
        if not owner_only_user(interaction.user):
            await interaction.response.send_message("❌ غير مسموح.", ephemeral=True)
            return

        embed = build_status_embed(None)
        view = VCPanelView()
        await interaction.response.send_message(embed=embed, view=view)

    except Exception as e:
        print("vcpanel error:", e)
        traceback.print_exc()
        try:
            if interaction.response.is_done():
                await interaction.followup.send("❌ صار خطأ في اللوحة.", ephemeral=True)
            else:
                await interaction.response.send_message("❌ صار خطأ في اللوحة.", ephemeral=True)
        except Exception:
            pass

@control_bot.command(name="vcpanel")
async def prefix_vcpanel(ctx):
    try:
        if not owner_only_user(ctx.author):
            await ctx.send("❌ غير مسموح.")
            return

        embed = build_status_embed(None)
        view = VCPanelView()
        await ctx.send(embed=embed, view=view)

    except Exception as e:
        print("prefix !vcpanel error:", e)
        traceback.print_exc()
        await ctx.send("❌ صار خطأ في إرسال اللوحة.")

@control_bot.tree.command(name="botmove", description="نقل بوت محدد إلى روم")
@app_commands.describe(bot_number="اختر البوت", channel="الروم")
@app_commands.choices(bot_number=BOT_CHOICES)
async def botmove(interaction: discord.Interaction, bot_number: app_commands.Choice[int], channel: discord.VoiceChannel):
    if not owner_only_user(interaction.user):
        await interaction.response.send_message("❌ غير مسموح.", ephemeral=True)
        return

    bot_instance = get_voice_bot(bot_number.value)
    if not bot_instance:
        await interaction.response.send_message("❌ البوت غير موجود.", ephemeral=True)
        return

    await interaction.response.defer(ephemeral=True)
    try:
        await bot_instance.manual_move(channel)
        await interaction.followup.send(f"✅ تم نقل Bot {bot_number.value} إلى {channel.mention}", ephemeral=True)
    except Exception as e:
        await interaction.followup.send(f"❌ فشل النقل: {e}", ephemeral=True)

@control_bot.tree.command(name="sethome", description="تغيير الروم الأساسي وحفظه")
@app_commands.describe(bot_number="اختر البوت", channel="الروم الأساسي الجديد")
@app_commands.choices(bot_number=BOT_CHOICES)
async def sethome(interaction: discord.Interaction, bot_number: app_commands.Choice[int], channel: discord.VoiceChannel):
    if not owner_only_user(interaction.user):
        await interaction.response.send_message("❌ غير مسموح.", ephemeral=True)
        return

    bot_instance = get_voice_bot(bot_number.value)
    if not bot_instance:
        await interaction.response.send_message("❌ البوت غير موجود.", ephemeral=True)
        return

    bot_instance.set_home_channel(channel.id)
    bot_instance.locked_to_home = True
    await bot_instance.return_home()

    await interaction.response.send_message(
        f"✅ تم حفظ الروم الأساسي لـ Bot {bot_number.value} = {channel.mention}"
    )

@control_bot.command(name="sethome")
async def prefix_sethome(ctx, bot_number: int, channel_id: int):
    try:
        if not owner_only_user(ctx.author):
            await ctx.send("❌ غير مسموح.")
            return

        bot_instance = get_voice_bot(bot_number)
        if not bot_instance:
            await ctx.send("❌ البوت غير موجود.")
            return

        guild = control_bot.get_guild(GUILD_ID)
        if guild is None:
            await ctx.send("❌ ما لقيت السيرفر.")
            return

        channel = guild.get_channel(channel_id)
        if not isinstance(channel, discord.VoiceChannel):
            await ctx.send("❌ هذا ليس روم صوتية.")
            return

        bot_instance.set_home_channel(channel.id)
        bot_instance.locked_to_home = True
        await bot_instance.return_home()

        await ctx.send(f"✅ تم حفظ الروم الأساسي لـ Bot {bot_number} = {channel.mention}")

    except Exception as e:
        print("prefix !sethome error:", e)
        traceback.print_exc()
        await ctx.send("❌ صار خطأ.")

@control_bot.tree.command(name="joinvc", description="إدخال بوت التحكم إلى روم")
@app_commands.describe(channel="الروم")
async def joinvc(interaction: discord.Interaction, channel: discord.VoiceChannel):
    if not owner_only_user(interaction.user):
        await interaction.response.send_message("❌ غير مسموح.", ephemeral=True)
        return

    await interaction.response.defer(ephemeral=True)
    try:
        if control_bot.voice_clients:
            await control_bot.voice_clients[0].move_to(channel)
        else:
            await channel.connect(reconnect=True, timeout=30)

        await interaction.followup.send(f"✅ دخل بوت التحكم إلى {channel.mention}", ephemeral=True)
    except Exception as e:
        await interaction.followup.send(f"❌ فشل الدخول: {e}", ephemeral=True)

@control_bot.tree.command(name="leavevc", description="إخراج بوت التحكم من الروم")
async def leavevc(interaction: discord.Interaction):
    if not owner_only_user(interaction.user):
        await interaction.response.send_message("❌ غير مسموح.", ephemeral=True)
        return

    if not control_bot.voice_clients:
        await interaction.response.send_message("❌ بوت التحكم ليس داخل أي روم.", ephemeral=True)
        return

    try:
        await control_bot.voice_clients[0].disconnect(force=True)
        await interaction.response.send_message("✅ خرج بوت التحكم من الروم.", ephemeral=True)
    except Exception as e:
        await interaction.response.send_message(f"❌ فشل الخروج: {e}", ephemeral=True)

# =========================
# CRASH PROTECTION
# =========================

async def run_bot_forever(bot_instance: commands.Bot, token: str, label: str):
    while True:
        try:
            if not token:
                raise ValueError(f"{label}: token missing")
            print(f"🚀 Starting {label} ...")
            await bot_instance.start(token)
        except Exception as e:
            print(f"💥 {label} crashed: {e}")
            traceback.print_exc()
        finally:
            try:
                if not bot_instance.is_closed():
                    await bot_instance.close()
            except Exception:
                pass
        print(f"🔁 Restarting {label} after {RESTART_DELAY}s ...")
        await asyncio.sleep(RESTART_DELAY)

async def main():
    tasks = []

    for bot_number, bot_instance in voice_bots.items():
        tasks.append(
            asyncio.create_task(
                run_bot_forever(bot_instance, BOT_TOKENS[bot_number], f"VoiceBot-{bot_number}")
            )
        )

    tasks.append(
        asyncio.create_task(
            run_bot_forever(control_bot, CONTROL_BOT_TOKEN, "ControlBot")
        )
    )

    await asyncio.gather(*tasks)

if __name__ == "__main__":
    asyncio.run(main())