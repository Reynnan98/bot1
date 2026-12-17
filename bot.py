import os
import re
import sqlite3
import datetime

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

intents = discord.Intents.default()
intents.members = True
intents.message_content = True
intents.voice_states = True
intents.moderation = True

bot = commands.Bot(command_prefix="!", intents=intents)

# ------------------------------------------------------------------ banco
db = sqlite3.connect("bot.db")
db.execute(
    """CREATE TABLE IF NOT EXISTS config (
        guild_id INTEGER PRIMARY KEY,
        canal_registro INTEGER,
        canal_logs INTEGER,
        cargo_registrado INTEGER
    )"""
)
db.execute(
    """CREATE TABLE IF NOT EXISTS registros (
        guild_id INTEGER,
        user_id INTEGER,
        nome TEXT,
        id_cliente TEXT,
        telefone TEXT,
        data TEXT,
        PRIMARY KEY (guild_id, user_id)
    )"""
)
db.commit()


def get_config(guild_id: int):
    row = db.execute(
        "SELECT canal_registro, canal_logs, cargo_registrado FROM config WHERE guild_id=?",
        (guild_id,),
    ).fetchone()
    if not row:
        return None
    return {"registro": row[0], "logs": row[1], "cargo": row[2]}


def save_config(guild_id, registro, logs, cargo):
    db.execute(
        "INSERT OR REPLACE INTO config VALUES (?,?,?,?)",
        (guild_id, registro, logs, cargo),
    )
    db.commit()


# ------------------------------------------------------------------ logs
async def send_log(guild: discord.Guild, title: str, description: str = "",
                   color=discord.Color.blurple(), fields: dict | None = None,
                   user: discord.abc.User | None = None):
    cfg = get_config(guild.id)
    if not cfg or not cfg["logs"]:
        return
    channel = guild.get_channel(cfg["logs"])
    if not channel:
        return
    embed = discord.Embed(title=title, description=description, color=color,
                          timestamp=discord.utils.utcnow())
    for k, v in (fields or {}).items():
        embed.add_field(name=k, value=str(v)[:1024] or "—", inline=False)
    if user:
        embed.set_author(name=f"{user} ({user.id})", icon_url=user.display_avatar.url)
    try:
        await channel.send(embed=embed)
    except discord.HTTPException:
        pass


# ------------------------------------------------------------------ registro
PHONE_RE = re.compile(r"^\+?\d{10,15}$")


class RegistroModal(discord.ui.Modal, title="Registro"):
    nome = discord.ui.TextInput(label="Nome", max_length=60, placeholder="Seu nome completo")
    id_cliente = discord.ui.TextInput(label="ID", max_length=30, placeholder="Seu ID")
    telefone = discord.ui.TextInput(label="Telefone", max_length=20, placeholder="+5511999999999")

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        member = interaction.user
        cfg = get_config(guild.id)
        if not cfg:
            return await interaction.response.send_message(
                "O bot ainda não foi configurado. Peça para um admin usar `/setup`.",
                ephemeral=True,
            )

        telefone = re.sub(r"[\s\-\(\)\.]", "", self.telefone.value)
        if not PHONE_RE.match(telefone):
            return await interaction.response.send_message(
                "Telefone inválido. Use só números, com DDD (ex: `+5511999999999`).",
                ephemeral=True,
            )

        nome = self.nome.value.strip()
        id_cliente = self.id_cliente.value.strip()

        ja_registrado = db.execute(
            "SELECT 1 FROM registros WHERE guild_id=? AND user_id=?",
            (guild.id, member.id),
        ).fetchone()

        db.execute(
            "INSERT OR REPLACE INTO registros VALUES (?,?,?,?,?,?)",
            (guild.id, member.id, nome, id_cliente, telefone,
             datetime.datetime.utcnow().isoformat()),
        )
        db.commit()

        avisos = []
        # dar cargo
        role = guild.get_role(cfg["cargo"]) if cfg["cargo"] else None
        if role:
            try:
                await member.add_roles(role, reason="Registro concluído")
            except discord.Forbidden:
                avisos.append("não consegui dar o cargo (o cargo do bot precisa estar acima dele)")
        # apelido
        try:
            await member.edit(nick=f"{nome} | {id_cliente}"[:32], reason="Registro concluído")
        except discord.Forbidden:
            avisos.append("não consegui mudar seu apelido")

        msg = "✅ Registro " + ("atualizado" if ja_registrado else "concluído") + " com sucesso!"
        if avisos:
            msg += "\n⚠️ " + "; ".join(avisos)
        await interaction.response.send_message(msg, ephemeral=True)

        await send_log(
            guild,
            "📝 Registro atualizado" if ja_registrado else "📝 Novo registro",
            color=discord.Color.green(),
            fields={"Nome": nome, "ID": id_cliente, "Telefone": telefone,
                    "Cargo": role.mention if role else "—"},
            user=member,
        )


class RegistroView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Registrar-se", style=discord.ButtonStyle.success,
                       emoji="📝", custom_id="registro:abrir")
    async def abrir(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RegistroModal())


# ------------------------------------------------------------------ comandos
@bot.event
async def on_ready():
    print(f"Online como {bot.user}")


@bot.event
async def setup_hook():
    bot.add_view(RegistroView())
    await bot.tree.sync()


@bot.tree.command(name="setup", description="Configura canais e cargo do sistema de registro")
@app_commands.default_permissions(administrator=True)
@app_commands.describe(
    cargo="Cargo entregue após o registro",
    canal_registro="Canal do painel de registro (se vazio, será criado)",
    canal_logs="Canal de logs (se vazio, será criado privado)",
)
async def setup(interaction: discord.Interaction, cargo: discord.Role,
                canal_registro: discord.TextChannel | None = None,
                canal_logs: discord.TextChannel | None = None):
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild

    if canal_logs is None:
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True),
        }
        canal_logs = await guild.create_text_channel("📜┃logs", overwrites=overwrites)

    if canal_registro is None:
        canal_registro = await guild.create_text_channel("📝┃registro")

    save_config(guild.id, canal_registro.id, canal_logs.id, cargo.id)

    embed = discord.Embed(
        title="📝 Registro",
        description="Clique no botão abaixo e preencha **nome**, **ID** e **telefone** "
                    "para liberar seu acesso ao servidor.",
        color=discord.Color.green(),
    )
    await canal_registro.send(embed=embed, view=RegistroView())

    await interaction.followup.send(
        f"✅ Configurado!\nRegistro: {canal_registro.mention}\nLogs: {canal_logs.mention}\nCargo: {cargo.mention}",
        ephemeral=True,
    )
    await send_log(guild, "⚙️ Sistema configurado", color=discord.Color.gold(),
                   fields={"Registro": canal_registro.mention, "Logs": canal_logs.mention,
                           "Cargo": cargo.mention}, user=interaction.user)


@bot.tree.command(name="registro_ver", description="Vê o registro de um membro")
@app_commands.default_permissions(administrator=True)
async def registro_ver(interaction: discord.Interaction, membro: discord.Member):
    row = db.execute(
        "SELECT nome, id_cliente, telefone, data FROM registros WHERE guild_id=? AND user_id=?",
        (interaction.guild.id, membro.id),
    ).fetchone()
    if not row:
        return await interaction.response.send_message("Esse membro não está registrado.", ephemeral=True)
    embed = discord.Embed(title=f"Registro de {membro}", color=discord.Color.blurple())
    embed.add_field(name="Nome", value=row[0])
    embed.add_field(name="ID", value=row[1])
    embed.add_field(name="Telefone", value=row[2])
    embed.add_field(name="Data (UTC)", value=row[3][:19].replace("T", " "))
    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="registro_lista", description="Lista todos os registros")
@app_commands.default_permissions(administrator=True)
async def registro_lista(interaction: discord.Interaction):
    rows = db.execute(
        "SELECT user_id, nome, id_cliente, telefone FROM registros WHERE guild_id=?",
        (interaction.guild.id,),
    ).fetchall()
    if not rows:
        return await interaction.response.send_message("Nenhum registro ainda.", ephemeral=True)
    linhas = [f"<@{u}> — **{n}** | ID `{i}` | 📞 {t}" for u, n, i, t in rows]
    texto = "\n".join(linhas)
    if len(texto) > 4000:
        texto = texto[:3990] + "\n…"
    await interaction.response.send_message(
        embed=discord.Embed(title=f"Registros ({len(rows)})", description=texto), ephemeral=True
    )


@bot.tree.command(name="registro_remover", description="Remove o registro de um membro e tira o cargo")
@app_commands.default_permissions(administrator=True)
async def registro_remover(interaction: discord.Interaction, membro: discord.Member):
    guild = interaction.guild
    cur = db.execute("DELETE FROM registros WHERE guild_id=? AND user_id=?", (guild.id, membro.id))
    db.commit()
    if cur.rowcount == 0:
        return await interaction.response.send_message("Esse membro não está registrado.", ephemeral=True)
    cfg = get_config(guild.id)
    if cfg and cfg["cargo"]:
        role = guild.get_role(cfg["cargo"])
        if role:
            try:
                await membro.remove_roles(role, reason="Registro removido")
            except discord.Forbidden:
                pass
    await interaction.response.send_message("🗑️ Registro removido.", ephemeral=True)
    await send_log(guild, "🗑️ Registro removido", color=discord.Color.red(),
                   fields={"Membro": membro.mention}, user=interaction.user)


# ------------------------------------------------------------------ eventos de log
@bot.event
async def on_member_join(m: discord.Member):
    await send_log(m.guild, "📥 Membro entrou", color=discord.Color.green(),
                   fields={"Conta criada": discord.utils.format_dt(m.created_at, "R")}, user=m)


@bot.event
async def on_member_remove(m: discord.Member):
    await send_log(m.guild, "📤 Membro saiu", color=discord.Color.orange(), user=m)


@bot.event
async def on_member_update(before: discord.Member, after: discord.Member):
    if before.nick != after.nick:
        await send_log(after.guild, "✏️ Apelido alterado", fields={
            "Antes": before.nick or "—", "Depois": after.nick or "—"}, user=after)
    added = set(after.roles) - set(before.roles)
    removed = set(before.roles) - set(after.roles)
    if added:
        await send_log(after.guild, "➕ Cargo adicionado", color=discord.Color.green(),
                       fields={"Cargo": ", ".join(r.mention for r in added)}, user=after)
    if removed:
        await send_log(after.guild, "➖ Cargo removido", color=discord.Color.red(),
                       fields={"Cargo": ", ".join(r.mention for r in removed)}, user=after)


@bot.event
async def on_message_delete(msg: discord.Message):
    if not msg.guild or msg.author.bot:
        return
    await send_log(msg.guild, "🗑️ Mensagem apagada", color=discord.Color.red(),
                   fields={"Canal": msg.channel.mention,
                           "Conteúdo": msg.content or "(sem texto)"}, user=msg.author)


@bot.event
async def on_message_edit(before: discord.Message, after: discord.Message):
    if not before.guild or before.author.bot or before.content == after.content:
        return
    await send_log(before.guild, "✏️ Mensagem editada", color=discord.Color.yellow(),
                   fields={"Canal": before.channel.mention,
                           "Antes": before.content or "—",
                           "Depois": after.content or "—",
                           "Link": after.jump_url}, user=before.author)


@bot.event
async def on_guild_channel_create(ch):
    await send_log(ch.guild, "📁 Canal criado", color=discord.Color.green(),
                   fields={"Canal": ch.mention if hasattr(ch, "mention") else ch.name})


@bot.event
async def on_guild_channel_delete(ch):
    await send_log(ch.guild, "📁 Canal deletado", color=discord.Color.red(),
                   fields={"Nome": ch.name})


@bot.event
async def on_guild_channel_update(before, after):
    if before.name != after.name:
        await send_log(after.guild, "📁 Canal renomeado",
                       fields={"Antes": before.name, "Depois": after.name})


@bot.event
async def on_guild_role_create(role: discord.Role):
    await send_log(role.guild, "🎭 Cargo criado", color=discord.Color.green(),
                   fields={"Cargo": role.name})


@bot.event
async def on_guild_role_delete(role: discord.Role):
    await send_log(role.guild, "🎭 Cargo deletado", color=discord.Color.red(),
                   fields={"Cargo": role.name})


@bot.event
async def on_voice_state_update(m: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
    if before.channel == after.channel:
        return
    if before.channel is None:
        desc = f"Entrou em {after.channel.mention}"
    elif after.channel is None:
        desc = f"Saiu de {before.channel.mention}"
    else:
        desc = f"Moveu de {before.channel.mention} para {after.channel.mention}"
    await send_log(m.guild, "🔊 Atividade de voz", desc, user=m)


@bot.event
async def on_member_ban(guild: discord.Guild, user: discord.User):
    await send_log(guild, "🔨 Membro banido", color=discord.Color.dark_red(), user=user)


@bot.event
async def on_member_unban(guild: discord.Guild, user: discord.User):
    await send_log(guild, "🕊️ Membro desbanido", color=discord.Color.green(), user=user)


@bot.event
async def on_app_command_completion(interaction: discord.Interaction, command):
    if interaction.guild:
        await send_log(interaction.guild, "⌨️ Comando usado",
                       fields={"Comando": f"/{command.qualified_name}",
                               "Canal": interaction.channel.mention if interaction.channel else "—"},
                       user=interaction.user)


if __name__ == "__main__":
    bot.run(TOKEN)
