import asyncio
import logging
import os
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.utils.markdown import hbold, hcode
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiohttp import web

# --- КОНФИГУРАЦИЯ ---
# Загружаем токен и ID админов из переменных окружения.
# Вы можете вписать значения прямо сюда, если не используете переменные окружения.
BOT_TOKEN = os.getenv("BOT_TOKEN") or "8797571036:AAG7W9SqhkQSULT7UtzMyChxE4uIihVnOU8"

# Укажите ID двух администраторов через запятую. Например: "123456789, 987654321"
ADMIN_IDS_STR = os.getenv("ADMIN_IDS") or "7112325938, 7213741349"

# Преобразуем строку с ID (например, "123,456") в список чисел
ADMIN_IDS = [int(admin_id.strip()) for admin_id in ADMIN_IDS_STR.split(',') if admin_id.strip().isdigit()]

if not ADMIN_IDS:
    print("⚠️ ВНИМАНИЕ: Список администраторов пуст. Укажите ID в ADMIN_IDS_STR, иначе сообщения не придут.")

# --------------------

# Включаем логирование, чтобы видеть ошибки в консоли
logging.basicConfig(level=logging.INFO)

# Инициализация бота и диспетчера
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Состояния для режима ответа
class ReplyState(StatesGroup):
    waiting_for_text = State()

@dp.message(CommandStart())
async def command_start_handler(message: Message):
    """
    Обработчик команды /start.
    """
    user_id = message.from_user.id

    # Если боту пишет один из администраторов
    if user_id in ADMIN_IDS:
        bot_info = await bot.get_me()
        bot_username = bot_info.username
        
        # Генерируем ссылку, которую вы будете постить в сторис
        # Ссылка выглядит как t.me/botname?start=anon
        link = f"https://t.me/{bot_username}?start=anon"
        
        await message.answer(
            f"👋 Привет, хозяин!\n\n"
            f"Вот твоя ссылка для сбора «анонимных» сообщений:\n"
            f"{hcode(link)}\n\n"
            f"Размести её в соцсетях. Когда кто-то напишет, ты увидишь всё."
        )
    
    # Если боту пишет кто-то другой (жертва)
    else:
        await message.answer(
            "👋 Привет! Это бот для анонимных сообщений.\n\n"
            "Напиши сюда всё, что думаешь об авторе ссылки. "
            "Твоё сообщение будет отправлено полностью анонимно! 🤫"
        )

# Обработчик нажатия кнопки "Ответить"
@dp.callback_query(F.data.startswith("reply_"))
async def callback_reply_handler(callback: CallbackQuery, state: FSMContext):
    # Извлекаем ID пользователя из callback_data
    user_id = callback.data.split("_")[1]
    
    # Сохраняем ID и переводим бота в режим ожидания ответа
    await state.update_data(target_user_id=user_id)
    await state.set_state(ReplyState.waiting_for_text)
    
    await callback.message.answer(f"✍️ Напиши ответ для пользователя {user_id}:")
    await callback.answer()

# Обработчик текста ответа (сработает только в состоянии waiting_for_text)
@dp.message(ReplyState.waiting_for_text)
async def admin_reply_handler(message: Message, state: FSMContext):
    data = await state.get_data()
    target_user_id = data.get("target_user_id")
    
    if target_user_id:
        try:
            await bot.send_message(
                chat_id=target_user_id,
                text=f"📩 <b>Ответ от администратора:</b>\n\n{message.text}",
                parse_mode="HTML"
            )
            await message.answer("✅ Ответ отправлен!")
        except Exception as e:
            await message.answer(f"❌ Ошибка отправки: {e}")
    
    # Сбрасываем состояние, чтобы админ снова мог получать обычные сообщения
    await state.clear()

@dp.message()
async def anonymous_message_handler(message: Message):
    """
    Обработчик всех текстовых сообщений.
    """
    # Если пишет один из админов, просто игнорируем или эхо (чтобы не спамить самому себе)
    if message.from_user.id in ADMIN_IDS:
        await message.answer("Вы администратор. Ждите сообщений от других.")
        return

    # Собираем данные о "анониме"
    sender_name = message.from_user.full_name
    sender_username = f"@{message.from_user.username}" if message.from_user.username else "Нет юзернейма"
    sender_id = message.from_user.id
    text = message.text or "Пользователь отправил не текст (фото/стикер)"

    # Формируем отчет для вас
    report_text = (
        f"🚨 <b>Новое «анонимное» сообщение!</b>\n\n"
        f"👤 <b>От кого:</b> {hbold(sender_name)}\n"
        f"🔗 <b>Username:</b> {sender_username}\n"
        f"🆔 <b>ID:</b> {hcode(sender_id)}\n"
        f"➖➖➖➖➖➖➖➖➖\n"
        f"💬 <b>Текст сообщения:</b>\n{text}"
    )

    # Добавляем кнопку "Ответить"
    reply_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="↩️ Ответить", callback_data=f"reply_{sender_id}")]
    ])

    try:
        # Отправляем отчет каждому администратору
        sent_to_admin = False
        for admin_id in ADMIN_IDS:
            try:
                await bot.send_message(chat_id=admin_id, text=report_text, parse_mode="HTML", reply_markup=reply_kb)
                sent_to_admin = True
            except Exception as e:
                logging.error(f"Не удалось отправить сообщение админу {admin_id}: {e}")
        
        if sent_to_admin:
            # Отвечаем пользователю, что всё "анонимно" отправлено
            await message.answer("✅ Твоё сообщение анонимно отправлено получателю!")
        else:
            await message.answer("Не удалось доставить сообщение администратору. Попробуйте позже.")
    except Exception as e:
        await message.answer("Произошла ошибка при отправке.")
        logging.error(f"General error in anonymous_message_handler: {e}")

async def main():
    # --- НАСТРОЙКА ДЛЯ RENDER ---
    # Запускаем фиктивный веб-сервер, чтобы Render не убил процесс.
    # Он будет слушать порт, который выдаст Render, или 8080 по умолчанию.
    app = web.Application()
    async def handle_ping(request):
        return web.Response(text="Bot is running!")
    app.router.add_get('/', handle_ping)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    # ----------------------------

    # Запуск процесса поллинга (ожидания сообщений)
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Бот выключен")
