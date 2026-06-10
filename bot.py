import os
import logging
import random
import base64
import httpx
from collections import defaultdict
from groq import Groq
from telegram import Update, LabeledPrice, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    PreCheckoutQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

WIN_CHANCE = 25

DONATION_TITLE = "❤️ Благотворительность"
DONATION_DESCRIPTION = "Поддержите нас звёздами Telegram!"
DONATION_OPTIONS = [10, 25, 50, 100]
PAYLOAD_PREFIX = "donation_stars_"
GAME_PRICE = 8

MAX_HISTORY = 10

groq_client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

chat_histories: dict[int, list[dict]] = defaultdict(list)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Привет! 👋\n\n"
        "Я умею три вещи:\n\n"
        "🤖 Напиши сообщение или отправь фото — отвечу с помощью ИИ!\n\n"
        "🎨 /imagine [описание] — сгенерирую картинку! (Soon)\n\n"
        "❤️ /donate — поддержать нас пожертвованием в Telegram Stars (10, 25, 50 или 100 ⭐)\n\n"
        f"⚽ /play — удар по воротам за ⭐{GAME_PRICE}. Повезёт — получишь подарок 🧸!\n\n"
        "🗑 /clear — очистить историю чата"
    )


async def clear(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    chat_histories[user_id].clear()
    await update.message.reply_text("🗑 История чата очищена. Начинаем с чистого листа!")


async def donate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [
        [InlineKeyboardButton(f"⭐ {amount} звёзд", callback_data=f"donate_{amount}")]
        for amount in DONATION_OPTIONS
    ]
    await update.message.reply_text(
        "Выберите сумму пожертвования:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def donate_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    amount = int(query.data.split("_")[1])
    await context.bot.send_invoice(
        chat_id=query.message.chat_id,
        title=DONATION_TITLE,
        description=DONATION_DESCRIPTION,
        payload=f"{PAYLOAD_PREFIX}{amount}",
        currency="XTR",
        prices=[LabeledPrice(label=DONATION_TITLE, amount=amount)],
    )


async def play(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await context.bot.send_invoice(
        chat_id=update.effective_chat.id,
        title="⚽ Удар по воротам",
        description=f"Заплати ⭐{GAME_PRICE} и попробуй выиграть 🧸",
        payload="football_game",
        currency="XTR",
        prices=[LabeledPrice("Удар по воротам", GAME_PRICE)],
        provider_token="",
    )


async def pre_checkout_query(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.pre_checkout_query
    if query.invoice_payload.startswith(PAYLOAD_PREFIX) or query.invoice_payload == "football_game":
        await query.answer(ok=True)
    else:
        await query.answer(ok=False, error_message="Что-то пошло не так...")


async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    payload = update.message.successful_payment.invoice_payload

    if payload == "football_game":
        await update.message.reply_text("⚽ Удар...")
        result = random.randint(1, 100)
        if result <= WIN_CHANCE:
            gifts = await context.bot.get_available_gifts()
            gift = gifts.gifts[0]
            await context.bot.send_gift(
                user_id=update.effective_user.id,
                gift_id=gift.id,
                text="🎉 Поздравляем! Ты выиграл подарок!",
                pay_for_upgrade=False,
            )
            await update.message.reply_text("🥅 ГОООЛ! Подарок отправлен!")
        else:
            await update.message.reply_text(
                "❌ Мимо ворот!\nПопробуй ещё раз."
            )
    else:
        stars = update.message.successful_payment.total_amount
        await update.message.reply_text(
            f"Спасибо за пожертвование в {stars} ⭐! Вы замечательны! ❤️"
        )


async def imagine(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    prompt = " ".join(context.args)
    if not prompt:
        await update.message.reply_text("Напиши описание картинки. Пример:\n/imagine закат над морем")
        return
    await update.message.chat.send_action("upload_photo")
    try:
        hf_token = os.environ.get("HF_TOKEN")
        url = "https://api-inference.huggingface.co/models/black-forest-labs/FLUX.1-schnell"
        headers = {"Authorization": f"Bearer {hf_token}"}
        payload = {"inputs": prompt}
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
        await update.message.reply_photo(photo=response.content, caption=f"🎨 {prompt}")
    except Exception as e:
        logger.error(f"Imagine error: {e}")
        await update.message.reply_text("Не удалось сгенерировать изображение. Попробуй позже.")


async def send_long_message(update, text: str, chunk_size: int = 4000) -> None:
    for i in range(0, len(text), chunk_size):
        await update.message.reply_text(text[i:i + chunk_size])


async def photo_reply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    photo = update.message.photo[-1]
    caption = update.message.caption or "Опиши что на этом фото"
    await update.message.chat.send_action("typing")
    try:
        file = await context.bot.get_file(photo.file_id)
        file_bytes = await file.download_as_bytearray()
        b64 = base64.b64encode(file_bytes).decode("utf-8")
        response = groq_client.chat.completions.create(
            model="meta-llama/llama-4-scout-17b-16e-instruct",
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": caption},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                ],
            }],
        )
        await send_long_message(update, response.choices[0].message.content)
    except Exception as e:
        logger.error(f"Groq photo error: {e}")
        await update.message.reply_text("Не удалось обработать фото. Попробуй позже.")


async def ai_reply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    user_text = update.message.text
    await update.message.chat.send_action("typing")
    try:
        history = chat_histories[user_id]
        history.append({"role": "user", "content": user_text})

        if len(history) > MAX_HISTORY * 2:
            history = history[-(MAX_HISTORY * 2):]
            chat_histories[user_id] = history

        response = groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=history,
        )
        assistant_text = response.choices[0].message.content
        history.append({"role": "assistant", "content": assistant_text})

        await send_long_message(update, assistant_text)
    except Exception as e:
        logger.error(f"Groq error: {e}")
        await update.message.reply_text("Произошла ошибка при обращении к ИИ. Попробуй позже.")


def main() -> None:
    token = os.environ.get("BOT_TOKEN")
    if not token:
        raise ValueError("BOT_TOKEN environment variable is not set")

    app = Application.builder().token(token).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("clear", clear))
    app.add_handler(CommandHandler("donate", donate))
    app.add_handler(CommandHandler("play", play))
    app.add_handler(CommandHandler("imagine", imagine))
    app.add_handler(CallbackQueryHandler(donate_callback, pattern=r"^donate_\d+$"))
    app.add_handler(PreCheckoutQueryHandler(pre_checkout_query))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))
    app.add_handler(MessageHandler(filters.PHOTO, photo_reply))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, ai_reply))

    logger.info("Bot is starting...")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()
