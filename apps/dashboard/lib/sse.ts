export function sseMessage(event: string, data: unknown) {
  return `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
}

export function sseHeartbeat() {
  return `event: heartbeat\ndata: {}\n\n`;
}
