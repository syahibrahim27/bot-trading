import { z } from "zod";

import { dailySummarySchema, formatDailySummary } from "./dailySummary.js";
import { formatHealthAlert, healthAlertSchema } from "./health.js";
import { formatOrderFilled, orderFilledSchema } from "./order.js";
import { formatPositionClosed, positionClosedSchema } from "./position.js";
import { formatRiskEvent, riskEventSchema } from "./risk.js";
import { formatSignalFinal, signalFinalSchema } from "./signal.js";

export type NotificationType =
  | "signal_final"
  | "order_filled"
  | "position_closed"
  | "risk_event"
  | "daily_summary"
  | "health_alert";

export type NotificationHandler = {
  type: NotificationType;
  schema: z.ZodTypeAny;
  format(payload: unknown): string;
};

export const handlersByChannel = {
  "notify:signal_final": {
    type: "signal_final",
    schema: signalFinalSchema,
    format(payload: unknown) {
      return formatSignalFinal(signalFinalSchema.parse(payload));
    }
  },
  "notify:order_filled": {
    type: "order_filled",
    schema: orderFilledSchema,
    format(payload: unknown) {
      return formatOrderFilled(orderFilledSchema.parse(payload));
    }
  },
  "notify:position_closed": {
    type: "position_closed",
    schema: positionClosedSchema,
    format(payload: unknown) {
      return formatPositionClosed(positionClosedSchema.parse(payload));
    }
  },
  "notify:risk_event": {
    type: "risk_event",
    schema: riskEventSchema,
    format(payload: unknown) {
      return formatRiskEvent(riskEventSchema.parse(payload));
    }
  },
  "notify:daily_summary": {
    type: "daily_summary",
    schema: dailySummarySchema,
    format(payload: unknown) {
      return formatDailySummary(dailySummarySchema.parse(payload));
    }
  },
  "notify:health_alert": {
    type: "health_alert",
    schema: healthAlertSchema,
    format(payload: unknown) {
      return formatHealthAlert(healthAlertSchema.parse(payload));
    }
  }
} as const satisfies Record<string, NotificationHandler>;

export type NotificationChannel = keyof typeof handlersByChannel;

export const notificationChannels = Object.keys(handlersByChannel) as NotificationChannel[];
