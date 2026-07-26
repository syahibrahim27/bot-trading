import { getServerSession } from "next-auth";
import { NextResponse } from "next/server";
import { z } from "zod";

import { authOptions } from "@/lib/auth";
import { encryptSecret, maskSecret } from "@/lib/crypto";
import { prisma } from "@/lib/db";

const keySchema = z.object({
  exchange: z.enum(["binance", "bybit", "okx"]),
  label: z.string().min(1),
  key: z.string().min(1),
  secret: z.string().min(1),
  passphrase: z.string().optional()
});

export async function GET() {
  try {
    const rows = await prisma.apiKey.findMany({ where: { isActive: true }, orderBy: { createdAt: "desc" } });
    return NextResponse.json(
      rows.map((row: any) => ({
        id: row.id,
        exchange: row.exchange,
        label: row.label,
        key: maskSecret(row.keyEncrypted),
        createdAt: row.createdAt
      }))
    );
  } catch {
    return NextResponse.json([]);
  }
}

export async function POST(request: Request) {
  const session = await getServerSession(authOptions);
  if (session?.user?.role === "viewer") return NextResponse.json({ error: "read only" }, { status: 403 });
  const parsed = keySchema.safeParse(await request.json());
  if (!parsed.success) return NextResponse.json({ error: parsed.error.flatten() }, { status: 400 });
  const key = encryptSecret(parsed.data.key);
  const secret = encryptSecret(parsed.data.secret);
  return NextResponse.json({ ok: true, masked: maskSecret(parsed.data.key), keyNonce: key.nonce, secretNonce: secret.nonce });
}
