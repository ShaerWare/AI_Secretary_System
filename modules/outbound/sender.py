"""Deliver an approved reply to the client from the orchestrator side.

The bot subprocess owns incoming traffic, but an approval happens in the admin
panel — long after the bot's request is gone. The orchestrator therefore builds
its own client from the instance row, the same way the linking flow does.
"""

import json
import logging

from modules.channels.whatsapp.bridge import get_bridge_client, is_bridge_instance
from modules.channels.whatsapp.service import whatsapp_instance_service
from whatsapp_bot.services.whatsapp_client import WhatsAppClient, split_text


logger = logging.getLogger(__name__)


class DeliveryError(Exception):
    """The reply could not be handed to the channel."""


async def send_whatsapp(instance_id: str, target: str, text: str) -> None:
    instance = await whatsapp_instance_service.get_instance_with_token(instance_id)
    if not instance:
        raise DeliveryError(f"WhatsApp-инстанс {instance_id} не найден")

    if is_bridge_instance(instance):
        client = get_bridge_client(instance)
    else:
        if not instance.get("access_token"):
            raise DeliveryError("У инстанса нет access_token для Cloud API")
        client = WhatsAppClient(
            phone_number_id=instance.get("phone_number_id") or "",
            access_token=instance["access_token"],
            app_secret=instance.get("app_secret") or "",
        )
    try:
        for chunk in split_text(text):
            await client.send_text(to=target, text=chunk)
    except Exception as e:  # httpx errors, bridge 4xx/5xx
        raise DeliveryError(str(e) or type(e).__name__) from e
    finally:
        await client.close()


async def send_telegram(bot_id: str, chat_id: str, text: str) -> None:
    import httpx

    from modules.channels.telegram.notify import send_message
    from modules.channels.telegram.service import bot_instance_service

    bot = await bot_instance_service.get_instance_with_token(bot_id)
    if not bot or not bot.get("bot_token"):
        raise DeliveryError(f"Telegram-бот {bot_id} не найден или без токена")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=10.0)) as client:
            for chunk in split_text(text):
                resp = await send_message(
                    client, bot["bot_token"], {"chat_id": chat_id, "text": chunk}
                )
                if resp.status_code == 403:
                    raise DeliveryError("Клиент остановил бота — напишите другим способом")
                if resp.status_code != 200:
                    raise DeliveryError(f"Telegram: {resp.status_code} {resp.text[:200]}")
    except httpx.HTTPError as e:
        # Only the type: the message of an httpx error carries the URL with the token.
        raise DeliveryError(f"Telegram недоступен ({type(e).__name__})") from e


async def send_widget(session_id: str, text: str) -> None:
    """The site chat has no push address: the message joins the dialogue, the open
    widget picks it up (``GET /widget/chat/session/{id}/pushed``), a closed one shows
    it with the history on the next visit."""
    from modules.chat.service import chat_service

    session = await chat_service.get_session(session_id)
    if not session or session.get("source") != "widget":
        raise DeliveryError("Диалог на сайте удалён")
    await chat_service.add_message(
        session_id, "assistant", text, extra_data=json.dumps({"pushed": True})
    )


async def deliver(channel: str, instance_id: str, target: str, text: str) -> None:
    if channel == "whatsapp":
        await send_whatsapp(instance_id, target, text)
        return
    if channel == "telegram":
        await send_telegram(instance_id, target, text)
        return
    if channel == "widget":
        await send_widget(target, text)
        return
    if channel == "email":
        from modules.channels.email.channel import DeliveryError as EmailDeliveryError
        from modules.channels.email.channel import send_reply

        try:
            await send_reply(instance_id, target, text)
        except EmailDeliveryError as e:
            raise DeliveryError(str(e)) from e
        return
    raise DeliveryError(f"Канал {channel} не поддерживает отправку из очереди")
