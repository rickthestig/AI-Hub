"""Request bodies: read with a size limit, and the 413 answer when one is too large."""
from starlette.responses import JSONResponse


class BodyTooLarge(Exception):
 """Raised by the server's guard when a body that declared no length grows past the cap; handlers turn it into a 413."""


def too_large(limit):
 return JSONResponse({'error':f'Request too large (limit {limit>>20} MiB)'},status_code=413)


async def read_body(request,limit):
 """Read the request body, or return None once it exceeds the limit."""
 parts=[]; size=0
 try:
  async for chunk in request.stream():
   size+=len(chunk)
   if size>limit: return None
   parts.append(chunk)
 except BodyTooLarge: return None
 return b''.join(parts)
