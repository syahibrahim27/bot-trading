import http from "node:http";

import { Counter, Registry, collectDefaultMetrics } from "prom-client";

export const metricsRegistry = new Registry();

collectDefaultMetrics({ register: metricsRegistry });

export const notificationsSentTotal = new Counter({
  name: "notifications_sent_total",
  help: "Telegram notifications sent successfully",
  labelNames: ["type"],
  registers: [metricsRegistry]
});

export const notificationsFailedTotal = new Counter({
  name: "notifications_failed_total",
  help: "Telegram notifications that failed after retries",
  labelNames: ["type"],
  registers: [metricsRegistry]
});

export const commandsReceivedTotal = new Counter({
  name: "commands_received_total",
  help: "Telegram commands received from authorized chats",
  labelNames: ["cmd"],
  registers: [metricsRegistry]
});

export function startMetricsServer(port: number): http.Server {
  const server = http.createServer((_request, response) => {
    response.setHeader("Content-Type", metricsRegistry.contentType);
    void metricsRegistry
      .metrics()
      .then((body) => response.end(body))
      .catch((error: unknown) => {
        response.statusCode = 500;
        response.end(String(error));
      });
  });

  server.listen(port);
  return server;
}
