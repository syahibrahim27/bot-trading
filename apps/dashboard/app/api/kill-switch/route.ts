import { getServerSession } from "next-auth";
import { NextResponse } from "next/server";

import { authOptions } from "@/lib/auth";
import { redis } from "@/lib/redis";

export const dynamic = "force-dynamic";

export async function GET() {
  const value = await redis().get("kill_switch:active");
  return NextResponse.json({ active: ["1", "true", "active"].includes(String(value).toLowerCase()) });
}

export async function POST() {
  const session = await getServerSession(authOptions);
  if (session?.user?.role === "viewer") return NextResponse.json({ error: "read only" }, { status: 403 });
  await redis().set("kill_switch:active", "1", "EX", 86400);
  await redis().publish("risk_events", "kill_switch:dashboard");
  return NextResponse.json({ active: true });
}

export async function DELETE() {
  const session = await getServerSession(authOptions);
  if (session?.user?.role === "viewer") return NextResponse.json({ error: "read only" }, { status: 403 });
  await redis().del("kill_switch:active");
  await redis().publish("risk_events", "kill_switch_deactivated:dashboard");
  return NextResponse.json({ active: false });
}
