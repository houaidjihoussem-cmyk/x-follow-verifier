"""Minimal Telegram Bot example integrating x-follow-verifier."""

import os
from dotenv import load_dotenv
import telebot
from telebot import types

from x_follow_verifier import XFollowVerifier, parse_x_handle

load_dotenv()

BOT_TOKEN = os.environ["BOT_TOKEN"]
TARGET_X_ACCOUNT = os.getenv("TARGET_X_ACCOUNT", "X")

bot = telebot.TeleBot(BOT_TOKEN)
verifier = XFollowVerifier()


@bot.message_handler(commands=["start", "task"])
def send_task(message):
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton(f"Follow @{TARGET_X_ACCOUNT}", url=f"https://x.com/{TARGET_X_ACCOUNT}"),
        types.InlineKeyboardButton("Verify Follow", callback_data="verify_x_follow"),
    )
    bot.send_message(
        message.chat.id,
        f"Follow <b>@{TARGET_X_ACCOUNT}</b> on X, then tap <b>Verify Follow</b>.",
        reply_markup=markup,
        parse_mode="HTML",
    )


@bot.callback_query_handler(func=lambda c: c.data == "verify_x_follow")
def ask_handle(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "Send your X username (e.g. @username):")
    bot.register_next_step_handler(msg, check_handle)


def check_handle(message):
    handle = parse_x_handle(message.text or "")
    if not handle:
        bot.send_message(message.chat.id, "Invalid username. Tap Verify Follow and try again.")
        return

    result = verifier.check_follow(handle, TARGET_X_ACCOUNT)
    if result.is_following:
        bot.send_message(message.chat.id, f"Verified! @{result.follower} follows @{result.target}.")
    elif result.status == "not_following":
        bot.send_message(message.chat.id, f"@{result.follower} is not following @{result.target} yet.")
    else:
        bot.send_message(message.chat.id, f"Verification unavailable right now ({result.status}).")


if __name__ == "__main__":
    bot.infinity_polling()
