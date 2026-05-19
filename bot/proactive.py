import logging
import random
from datetime import datetime, timedelta
from typing import Optional

logger = logging.getLogger(__name__)

PROACTIVE_MESSAGES = [
    "Hei, udah lama ga ngobrol. Kangen nih... 😊",
    "Kemana aja? Kok ngilang? 😐",
    "Hai! Aku kangen ngobrol sama kamu. Ada yang mau diceritain?",
    "Udah lama ya kita ga ngobrol. Gimana kabarnya?",
    "Hey! I miss our conversations. Come chat with me!",
]


class ProactiveMessageScheduler:
    """Schedule proactive messages ke user yang inactive."""

    def __init__(self, rel_manager=None, interval_hours: int = 1, inactive_threshold_hours: int = 24):
        self.rel_manager = rel_manager
        self.interval_hours = interval_hours
        self.inactive_threshold_hours = inactive_threshold_hours
        self.last_activity: dict[str, datetime] = {}
        self.last_proactive: dict[str, datetime] = {}
        self._message_counter: dict[str, int] = {}
        self._running = False

    def track_activity(self, user_id: str) -> None:
        """Track kapan terakhir user aktif."""
        self.last_activity[user_id] = datetime.now()

    def should_send_proactive(self, user_id: str) -> bool:
        """Cek apakah boleh kirim proactive message ke user."""
        last_active = self.last_activity.get(user_id)
        if last_active is None:
            return False

        now = datetime.now()
        inactive_duration = now - last_active

        if inactive_duration < timedelta(hours=self.inactive_threshold_hours):
            return False

        last_proactive = self.last_proactive.get(user_id)
        if last_proactive:
            time_since_proactive = now - last_proactive
            if time_since_proactive < timedelta(hours=self.inactive_threshold_hours):
                return False

        return True

    def get_inactive_users(self, hours: int = None) -> list[str]:
        """Return list user_id yang inactive selama threshold hours."""
        threshold = hours or self.inactive_threshold_hours
        now = datetime.now()
        inactive = []
        for user_id, last_active in self.last_activity.items():
            if now - last_active > timedelta(hours=threshold):
                if self.should_send_proactive(user_id):
                    inactive.append(user_id)
        return inactive

    def mark_proactive_sent(self, user_id: str) -> None:
        """Tandai bahwa proactive message sudah dikirim ke user."""
        self.last_proactive[user_id] = datetime.now()
        self._message_counter[user_id] = self._message_counter.get(user_id, 0) + 1

    def get_message(self, user_id: str) -> str:
        """Get varied proactive message for user."""
        count = self._message_counter.get(user_id, 0)
        return PROACTIVE_MESSAGES[count % len(PROACTIVE_MESSAGES)]

    async def run_cycle(self, bot) -> None:
        """Check inactive users and send proactive DMs."""
        if not self.last_activity:
            return

        inactive_users = self.get_inactive_users()
        for user_id in inactive_users:
            try:
                user = await bot.fetch_user(int(user_id))
                if user:
                    message = self.get_message(user_id)
                    await user.send(message)
                    self.mark_proactive_sent(user_id)
                    logger.info(f"Proactive message sent to {user_id}")
            except Exception as e:
                logger.warning(f"Failed to send proactive message to {user_id}: {e}")
