from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

CONTACTS_GROUP = "contacts"
BRAIN_GROUP = "brain"


def broadcast(group: str, event_type: str, payload: dict) -> None:
    """Send a realtime event to a Channels group.

    Mirrors the original per-view helper: an unavailable channel layer must never
    break an API response, so failures are swallowed.
    """
    channel_layer = get_channel_layer()
    if not channel_layer:
        return

    try:
        async_to_sync(channel_layer.group_send)(
            group,
            {
                "type": "group.event",
                "event": {"type": event_type, "payload": payload},
            },
        )
    except Exception:  # pragma: no cover - fallback when channel layer unavailable
        pass
