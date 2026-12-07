import asyncio

from fastapi import WebSocket, WebSocketDisconnect

from transports.framing import SERVICE, COMMAND, EVENT
from transports.session import SerSession


async def simulation_gatt(socket: WebSocket, *, mode, executor, modules, connectivity=None, native=None):
    if mode != "simulation" or socket.headers.get("origin") not in {
        "http://localhost:5173", "http://127.0.0.1:5173",
        "http://localhost:8000", "http://127.0.0.1:8000",
    }:
        await socket.close(code=1008)
        return
    await socket.accept()
    session = SerSession(executor, modules, connectivity, native)
    subscribed = False
    queue = asyncio.Queue(maxsize=4096)
    notifications = asyncio.Lock()

    async def notify(packets):
        async with notifications:
            for frame in packets:
                await socket.send_json({"operation": "notification", "characteristic": EVENT, "value": list(frame)})

    async def publish():
        while True:
            await notify(await session.events.get())

    async def process_writes():
        while True:
            value = await queue.get()
            await notify(await session.write(value))

    async def close_disconnected():
        await session.disconnected.wait()
        await socket.close(code=1000)

    worker = asyncio.create_task(process_writes())
    publisher = asyncio.create_task(publish())
    monitor = asyncio.create_task(session.monitor())
    disconnect_monitor = asyncio.create_task(close_disconnected())
    try:
        while True:
            request = await socket.receive_json()
            operation = request.get("operation")
            if operation == "discover":
                await socket.send_json({"operation": "discovered", "service": SERVICE, "command": COMMAND, "event": EVENT})
            elif operation == "subscribe" and request.get("characteristic") == EVENT:
                subscribed = True
                await socket.send_json({"operation": "subscribed"})
            elif operation == "write" and subscribed and request.get("characteristic") == COMMAND:
                raw = request.get("value")
                if not isinstance(raw, list) or not 8 <= len(raw) <= 20 or any(type(byte) is not int or not 0 <= byte <= 255 for byte in raw) or queue.full():
                    await socket.close(code=1008)
                    return
                value = bytes(raw)
                await socket.send_json({"operation": "write_ack"})
                await queue.put(value)
            else:
                await socket.close(code=1008)
                return
    except (WebSocketDisconnect, ValueError, TypeError):
        pass
    finally:
        for task in (worker, publisher, monitor, disconnect_monitor):
            task.cancel()
        await asyncio.gather(worker, publisher, monitor, disconnect_monitor, return_exceptions=True)
        await session.close()
