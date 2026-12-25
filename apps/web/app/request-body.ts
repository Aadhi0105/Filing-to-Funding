export async function readBoundedBody(request: Request, maxBytes: number) {
  const reader = request.body?.getReader();
  if (!reader) return new Uint8Array();
  const data = new Uint8Array(maxBytes);
  let offset = 0;
  try {
    for (;;) {
      const chunk = await reader.read();
      if (chunk.done) return data.subarray(0, offset);
      if (offset + chunk.value.length > data.length) {
        await reader.cancel();
        return null;
      }
      data.set(chunk.value, offset);
      offset += chunk.value.length;
    }
  } finally {
    reader.releaseLock();
  }
}
