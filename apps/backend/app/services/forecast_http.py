"""Reuse validated, serialized GET responses only within the same ERP generation."""
from fastapi import Request, Response
from fastapi.routing import APIRoute


class ForecastRoute(APIRoute):
    def get_route_handler(self):
        original = super().get_route_handler()

        async def handle(request: Request):
            cache = request.app.state.source.responses
            key = (request.url.path, request.scope["query_string"])
            if key in cache:
                cache.move_to_end(key)
                return Response(cache[key], media_type="application/json")
            response = await original(request)
            if response.status_code == 200:
                cache[key] = response.body
                if len(cache) > 64:
                    cache.popitem(last=False)
            return response

        return handle
