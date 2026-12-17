# 📝 Bot de Registro para Discord

Bot em Python (discord.py) que registra membros com **nome, ID e telefone**, entrega um **cargo** automaticamente e mantém um **canal de logs** com a atividade do servidor.

## ✨ Funcionalidades

- Painel de registro com botão e formulário (nome, ID, telefone)
- Validação do telefone
- Cargo entregue automaticamente e apelido ajustado para `Nome | ID`
- Criação automática dos canais de registro e de logs (ou use os seus)
- Logs de: registros, entrada/saída, mensagens apagadas/editadas, cargos, apelidos, canais, voz, bans e comandos
- Comandos de administração para consultar, listar e remover registros
- Dados salvos em SQLite (`bot.db`)

## 🚀 Instalação

```bash
git clone https://github.com/SEU_USUARIO/bot-registro.git
cd bot-registro
pip install -r requirements.txt
cp .env.example .env   # coloque o token do bot no .env
python bot.py
```

## ⚙️ Configuração no Discord

1. Crie o bot no [Developer Portal](https://discord.com/developers/applications).
2. Ative as **Privileged Intents**: Presence, Server Members e Message Content.
3. Convide o bot com as permissões: Gerenciar Cargos, Gerenciar Canais, Gerenciar Apelidos, Ver Log de Auditoria (ou Administrador).
4. No servidor, o cargo do bot deve ficar **acima** do cargo de registro.
5. Use `/setup cargo:@SeuCargo`.

## 💬 Comandos (somente administradores)

| Comando | Descrição |
|---|---|
| `/setup cargo [canal_registro] [canal_logs]` | Configura o sistema e publica o painel |
| `/registro_ver membro` | Mostra o registro de um membro |
| `/registro_lista` | Lista todos os registros |
| `/registro_remover membro` | Remove o registro e tira o cargo |

## 🔒 Segurança

- Nunca suba o `.env` nem o `bot.db` (já estão no `.gitignore`).
- Os dados de registro (inclusive telefones) são pessoais: use apenas com consentimento dos membros e proteja o banco.

## 📄 Licença

MIT
