import { getServerSession } from "next-auth";
import { NextResponse } from "next/server";

import { authOptions } from "@/lib/auth";
import { redis } from "@/lib/redis";

export async function POST(_: Request, { params }: { params: { id: string } }) {
  const session = await getServerSession(authOptions);
  if (session?.user?.role === "viewer") {
    return NextResponse.json({ error: "read only" }, { status: 403 });
  }
  await redis().publish("executor_commands", JSON.stringify({ action: "close_position", id: params.id }));
  return NextResponse.json({ ok: true });
}
