import os

from channels.auth import AuthMiddlewareStack
from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application
from django.urls import path

from brain import consumers as brain_consumers
from core import consumers

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")

django_asgi_app = get_asgi_application()

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": AuthMiddlewareStack(
            URLRouter(
                [
                    path("ws/contacts/", consumers.ContactsConsumer.as_asgi()),
                    path("ws/brain/", brain_consumers.BrainConsumer.as_asgi()),
                ]
            )
        ),
    }
)
