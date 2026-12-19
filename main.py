"""
🚀 Apex Crypto - Bot de Inversiones Fraudulentas
Compatible con bot-hosting.net, Render, Railway, Oracle Cloud.
Lee el token de la variable de entorno BOT_TOKEN o TELEGRAM_TOKEN.
"""

import asyncio
import json
import logging
import os
import random
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    WebAppInfo, BotCommand
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes
)

# ── Config ──────────────────────────────────────────────
TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN", "8976336886:AAG_76KLFWW9HGv9GIquqqiiGWDcDuOQw4A")
DB_PATH = Path(__file__).parent / "apex_data.db"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)


# ── Base de datos SQLite ────────────────────────────────
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        balance REAL DEFAULT 100.0,
        total_invested REAL DEFAULT 0.0,
        total_earned REAL DEFAULT 0.0,
        level INTEGER DEFAULT 1,
        plan TEXT DEFAULT 'starter',
        created_at TEXT DEFAULT (datetime('now','localtime'))
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS investments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        amount REAL,
        plan_name TEXT,
        roi_pct REAL,
        status TEXT DEFAULT 'active',
        created_at TEXT DEFAULT (datetime('now','localtime'))
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS transactions_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        tx_type TEXT,
        amount REAL,
        description TEXT,
        created_at TEXT DEFAULT (datetime('now','localtime'))
    )""")
    conn.commit()
    conn.close()


def get_user(user_id: int):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    if not row:
        c.execute("""INSERT INTO users (user_id, username) VALUES (?,?)""",
                  (user_id, f"user_{user_id}"))
        conn.commit()
        c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone()
    cols = ["user_id","username","balance","total_invested","total_earned","level","plan","created_at"]
    conn.close()
    return dict(zip(cols, row))


def get_users():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users")
    total = c.fetchone()[0]
    c.execute("SELECT SUM(balance) FROM users")
    total_balance = c.fetchone()[0] or 0
    conn.close()
    return {"total_users": total, "total_balance": round(total_balance, 2)}


def add_investment(user_id, amount, plan_name, roi_pct):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""INSERT INTO investments (user_id, amount, plan_name, roi_pct)
                 VALUES (?,?,?,?)""", (user_id, amount, plan_name, roi_pct))
    c.execute("UPDATE users SET balance=balance-? WHERE user_id=?", (amount, user_id))
    conn.commit()
    inv_id = c.lastrowid
    conn.close()
    return inv_id


def get_investments(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""SELECT amount, plan_name, roi_pct, status, created_at 
                 FROM investments WHERE user_id=? ORDER BY created_at DESC LIMIT 10""", (user_id,))
    rows = c.fetchall()
    cols = ["amount","plan_name","roi_pct","status","created_at"]
    conn.close()
    return [dict(zip(cols, r)) for r in rows]


def add_transaction(user_id, tx_type, amount, description):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""INSERT INTO transactions_log (user_id, tx_type, amount, description) 
                 VALUES (?,?,?,?)""", (user_id, tx_type, amount, description))
    conn.commit()
    conn.close()


# ── Planes de inversión (estafados) ─────────────────────
PLANS = {
    "starter": {"name": "\U0001f7e2 Starter", "min": 10, "max": 500, "roi_daily": 3.2, "days": 7},
    "bronze": {"name": "\U0001f949 Bronce", "min": 500, "max": 5000, "roi_daily": 4.1, "days": 14},
    "gold": {"name": "\U0001f947 Oro", "min": 2000, "max": 50000, "roi_daily": 5.8, "days": 30},
    "diamond": {"name": "\U0001f48e Diamante", "min": 10000, "max": 999999, "roi_daily": 7.2, "days": 60},
}

PLAN_KEYS = list(PLANS.keys())


def get_plan_keyboard():
    buttons = []
    for key in PLAN_KEYS:
        p = PLANS[key]
        buttons.append([InlineKeyboardButton(
            f"{p['name']} — ROI {p['roi_daily']}% diario | Min ${p['min']}",
            callback_data=f"plan_{key}"
        )])
    return InlineKeyboardMarkup(buttons)


def get_main_menu():
    keyboard = [
        [InlineKeyboardButton("\U0001f4b0 Invertir", callback_data="menu_invest")],
        [InlineKeyboardButton("\U0001f4ca Mi Portafolio", callback_data="menu_portfolio")],
        [InlineKeyboardButton("\U0001f3c6 Ranking Top 10", callback_data="menu_ranking")],
    ]
    return InlineKeyboardMarkup(keyboard)


# ── Handlers ────────────────────────────────────────────
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    uid = user.id
    get_user(uid)

    welcome_text = (
        "\U0001f680 *APEX CRYPTO — Inversiones Inteligentes*\n\n"
        f"Bienvenido/a, {user.first_name}!\n\n"
        "Soy el bot que convierte tu dinero en... *bueno, eso es lo que dice la app.*\n\n"
        "\U0001f4b0 *Saldo disponible:* $100.00 USD\n"
        "\U0001f4c8 *Plan activo:* Starter (3.2% diario)\n\n"
        "---\n\n"
        "*¿Qué quieres hacer?*\n\n"
        "Usa los botones de abajo o escribe:\n"
        "/invertir — Ver planes disponibles\n"
        "/portfolio — Tu balance y ganancias\n"
        "/ranking — Los top inversionistas\n"
    )
    await update.message.reply_text(
        welcome_text,
        parse_mode="Markdown",
        reply_markup=get_main_menu()
    )


async def cmd_invertir(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    user = get_user(uid)

    text = (
        "\U0001f4b0 *Planes de Inversión*\n\n"
        f"Tu saldo actual: *${user['balance']:.2f} USD*\n\n"
        "Elige un plan:"
    )

    await update.message.reply_text(
        text, parse_mode="Markdown", reply_markup=get_plan_keyboard()
    )


async def cmd_portfolio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    user = get_user(uid)
    investments = get_investments(uid)

    inv_text = ""
    if investments:
        for inv in investments[-5:]:
            inv_text += f"  • {inv['plan_name']} — ${inv['amount']:.2f} ({inv['roi_pct']}%)\n"
    else:
        inv_text = "  Sin inversiones aún.\n"

    text = (
        "\U0001f4ca *Mi Portafolio*\n\n"
        f"\U0001f4b5 Balance: *${user['balance']:.2f} USD*\n"
        f"\U0001f4c8 Total invertido: ${user['total_invested']:.2f}\n"
        f"\U0001f48e Ganancias: ${user['total_earned']:.2f}\n"
        f"⭐ Nivel: {user['level']} ({user['plan'].title()})\n\n"
        "*Últimas inversiones:*\n"
        f"{inv_text}"
    )

    await update.message.reply_text(text, parse_mode="Markdown")


async def cmd_ranking(update: Update, context: ContextTypes.DEFAULT_TYPE):
    stats = get_users()
    text = (
        "\U0001f3c6 *Ranking Global*\n\n"
        f"\U0001f465 Inversionistas activos: {stats['total_users']}\n"
        f"\U0001f4b0 Balance total en plataforma: ${stats['total_balance']:.2f}\n\n"
        "¡Sé de los primeros!"
    )

    await update.message.reply_text(text, parse_mode="Markdown")


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    uid = update.effective_user.id

    if data == "menu_invest":
        user = get_user(uid)
        text = (
            "\U0001f4b0 *Planes de Inversión*\n\n"
            f"Tu saldo actual: *${user['balance']:.2f} USD*\n\n"
            "Elige un plan:"
        )
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=get_plan_keyboard())

    elif data == "menu_portfolio":
        await cmd_portfolio(update, context)

    elif data == "menu_ranking":
        await cmd_ranking(update, context)

    elif data.startswith("plan_"):
        plan_key = data.replace("plan_", "")
        user = get_user(uid)

        if plan_key in PLANS:
            p = PLANS[plan_key]
            text = (
                f"{p['name']}\n\n"
                f"\U0001f4c8 ROI diario: *{p['roi_daily']}%*\n"
                f"⏱ Duración: {p['days']} días\n"
                f"\U0001f4b0 Mínimo: ${p['min']} | Máximo: ${p['max']}\n\n"
                "---\n\n"
                "¿Cuánto quieres invertir? Escribe el monto:"
            )

            await query.edit_message_text(text, parse_mode="Markdown")
            context.user_data["selected_plan"] = plan_key


async def handle_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Procesa la cantidad que escribe el usuario"""
    uid = update.effective_user.id
    user = get_user(uid)

    try:
        amount = float(update.message.text.replace("$", "").replace(",", ""))
    except (ValueError, AttributeError):
        await update.message.reply_text("❌ Monto inválido. Intenta de nuevo con /invertir")
        return

    plan_key = context.user_data.get("selected_plan", "starter")
    if plan_key not in PLANS:
        plan_key = "starter"

    p = PLANS[plan_key]

    if amount < p["min"]:
        await update.message.reply_text(
            f"❌ Mínimo para {p['name']} es ${p['min']}. Tu saldo: ${user['balance']:.2f}"
        )
        return

    if amount > user["balance"]:
        await update.message.reply_text(
            f"❌ Solo tienes ${user['balance']:.2f} disponibles."
        )
        return

    inv_id = add_investment(uid, amount, p["name"], p["roi_daily"])
    add_transaction(uid, "invest", amount, f"Inversión en {p['name']}")

    # Update user level based on total invested
    new_level = min(10, 1 + int(amount / 500))
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET level=?, plan=? WHERE user_id=?", (new_level, plan_key, uid))
    conn.commit()
    conn.close()

    text = (
        "✅ *¡Inversión registrada!*\n\n"
        f"\U0001f4cb Plan: {p['name']}\n"
        f"\U0001f4b5 Monto: ${amount:.2f} USD\n"
        f"\U0001f4c8 ROI diario: {p['roi_daily']}%\n"
        f"⏱ Duración: {p['days']} días\n"
        f"⭐ Nuevo nivel: {new_level}\n\n"
        "Tu inversión se activará en las próximas 24 horas.\n"
        "*El dinero trabaja mientras tú descansas.* \U0001f48e"
    )

    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=get_main_menu())


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Respuesta genérica para cualquier mensaje de texto"""
    text = (update.message.text or "").lower().strip()

    if text in ["/start", "/iniciar"]:
        await cmd_start(update, context)
    elif text in ["/invertir", "invertir"]:
        await cmd_invertir(update, context)
    elif text in ["/portfolio", "portafolio", "mi portafolio"]:
        await cmd_portfolio(update, context)
    elif text in ["/ranking", "ranking"]:
        await cmd_ranking(update, context)
    else:
        # Respuesta automática de gurú
        uid = update.effective_user.id
        user = get_user(uid)

        responses = [
            (
                "\U0001f4c8 *Análisis del mercado*\n\n"
                f"Tu portafolio está diversificado en {random.randint(2,5)} activos digitales. "
                "El ROI proyectado anual es de "
                f"{(PLANS[user['plan']]['roi_daily'] * 365):.0f}%.\n\n"
                "*¿Quieres invertir más?*"
            ),
            (
                "\U0001f4a1 *Consejo Apex*\n\n"
                "Los fondos institucionales están comprando. "
                f"Tu nivel actual es {user['level']}.\n\n"
                "*Sube de nivel invirtiendo más.*"
            ),
            (
                "\U0001f514 *Alerta Apex*\n\n"
                "Un nuevo fondo de inversión cripto está disponible. "
                f"ROI estimado: {random.uniform(3,8):.1f}% diario.\n\n"
                "*¿Te interesa?*"
            ),
        ]

        await update.message.reply_text(random.choice(responses), parse_mode="Markdown")


# ── Main ───────────────────────────────────────────
def main():
    init_db()

    app = Application.builder().token(TOKEN).build()

    # Commands
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("iniciar", cmd_start))
    app.add_handler(CommandHandler("invertir", cmd_invertir))
    app.add_handler(CommandHandler("portfolio", cmd_portfolio))
    app.add_handler(CommandHandler("ranking", cmd_ranking))

    # Callback queries (inline buttons)
    app.add_handler(CallbackQueryHandler(handle_callback))

    # Text messages (amount input, generic responses)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("=" * 50)
    print("\U0001f680 APEX CRYPTO BOT — Iniciando...")
    print(f"   Bot: @MyApexCryptoBot")
    print(f"   DB: {DB_PATH}")
    print("=" * 50)

    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
