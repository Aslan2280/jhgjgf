import asyncio

import app_context

import handlers
from funcs import _load_maintenance_state, setup_middlewares

setup_middlewares(app_context.dp)
app_context.TECH_TIMEOUT = bool(_load_maintenance_state().get("enabled"))


async def main():
    await app_context.bot.delete_webhook(drop_pending_updates=True)
    await app_context.dp.start_polling(app_context.bot)


if __name__ == "__main__":
    asyncio.run(main())
