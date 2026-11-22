"""Conexión en tiempo real del panel.

Cada pestaña abierta del panel mantiene un WebSocket en /ws/app/. Por ahí llegan
los mensajes del chat y, en la próxima fase, los avisos de videollamada.
"""
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from . import servicios


class AppConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated or not user.is_active:
            await self.close(code=4401)
            return
        self.user = user
        self.grupos = [servicios.grupo_usuario(user.pk), servicios.GRUPO_COMUNIDAD]
        if user.es_equipo:
            self.grupos.append(servicios.GRUPO_EQUIPO)
        for g in self.grupos:
            await self.channel_layer.group_add(g, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        for g in getattr(self, "grupos", []):
            await self.channel_layer.group_discard(g, self.channel_name)

    async def receive_json(self, contenido, **kwargs):
        accion = contenido.get("accion")
        try:
            if accion == "enviar":
                msj = await database_sync_to_async(servicios.enviar_mensaje)(self.user, contenido.get("conversacion"), contenido.get("texto"))
                await self.send_json({"tipo": "enviado", "temporal": contenido.get("temporal"), "id": msj.pk})
            elif accion == "leido":
                await database_sync_to_async(servicios.marcar_leido)(self.user, contenido.get("conversacion"))
            elif accion == "escribiendo":
                await database_sync_to_async(servicios.avisar_escribiendo)(self.user, contenido.get("conversacion"))
            elif accion == "eliminar":
                await database_sync_to_async(servicios.eliminar_mensaje)(self.user, contenido.get("mensaje"))
        except servicios.ErrorChat as e:
            await self.send_json({"tipo": "error", "mensaje": str(e), "temporal": contenido.get("temporal")})

    # --- eventos que llegan desde el servidor ---
    async def chat_mensaje(self, evento):
        await self.send_json({"tipo": "mensaje", "mensaje": evento["mensaje"], "propio": evento["mensaje"]["autor_id"] == self.user.pk, "titulo": evento.get("titulo", "")})

    async def chat_eliminado(self, evento):
        await self.send_json({"tipo": "eliminado", "mensaje": evento["mensaje"]})

    async def chat_escribiendo(self, evento):
        if evento["usuario_id"] != self.user.pk:
            await self.send_json({"tipo": "escribiendo", "conversacion": evento["conversacion"], "nombre": evento["nombre"]})

    async def chat_nueva(self, evento):
        await self.send_json({"tipo": "nueva_conversacion", "conversacion": evento["conversacion"]})

    # Eventos genéricos (videollamadas y futuros módulos)
    async def fmu_evento(self, evento):
        await self.send_json({"tipo": evento["evento"], "datos": evento["datos"]})
