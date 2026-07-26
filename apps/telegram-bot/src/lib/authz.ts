import type { Context } from "telegraf";

import type { AppConfig } from "../config.js";

export function chatIdFromContext(ctx: Context): string | null {
  const id = ctx.chat?.id;
  return id === undefined ? null : String(id);
}

export function isAuthorizedChat(ctx: Context, config: AppConfig): boolean {
  const chatId = chatIdFromContext(ctx);
  return chatId !== null && config.adminChatIds.includes(chatId);
}

export async function requireAdmin(ctx: Context, config: AppConfig): Promise<boolean> {
  if (isAuthorizedChat(ctx, config)) return true;
  await ctx.reply("unauthorized");
  return false;
}
