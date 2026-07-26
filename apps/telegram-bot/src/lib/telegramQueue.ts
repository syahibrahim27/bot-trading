import type { Telegraf } from "telegraf";

import { notificationsFailedTotal, notificationsSentTotal } from "../metrics.js";
import type { logger } from "./logger.js";

type QueueItem = {
  chatId: string;
  message: string;
  type: string;
  attempts: number;
};

export class TelegramQueue {
  private readonly queue: QueueItem[] = [];
  private timer: NodeJS.Timeout | null = null;

  constructor(
    private readonly bot: Telegraf,
    private readonly rateLimitPerSecond: number,
    private readonly log: typeof logger
  ) {}

  start(): void {
    if (this.timer !== null) return;
    const intervalMs = Math.max(1, Math.floor(1000 / this.rateLimitPerSecond));
    this.timer = setInterval(() => {
      void this.flushOne();
    }, intervalMs);
  }

  stop(): void {
    if (this.timer === null) return;
    clearInterval(this.timer);
    this.timer = null;
  }

  enqueue(chatId: string, message: string, type: string): void {
    this.queue.push({ chatId, message, type, attempts: 0 });
  }

  size(): number {
    return this.queue.length;
  }

  private async flushOne(): Promise<void> {
    const item = this.queue.shift();
    if (!item) return;

    try {
      await this.bot.telegram.sendMessage(item.chatId, item.message, {
        parse_mode: "MarkdownV2",
        link_preview_options: { is_disabled: true }
      });
      notificationsSentTotal.inc({ type: item.type });
    } catch (error) {
      const nextAttempts = item.attempts + 1;
      if (nextAttempts < 3) {
        const retryDelayMs = 250 * 2 ** nextAttempts;
        setTimeout(() => {
          this.queue.unshift({ ...item, attempts: nextAttempts });
        }, retryDelayMs);
        return;
      }

      notificationsFailedTotal.inc({ type: item.type });
      this.log.error({ error, type: item.type, chatId: item.chatId }, "telegram send failed after retries");
    }
  }
}
