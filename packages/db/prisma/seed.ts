import bcrypt from "bcryptjs";
import { PrismaClient } from "@prisma/client";
import { Decimal } from "@prisma/client/runtime/library";

interface JsonObject {
  [key: string]: JsonValue;
}

type JsonValue = string | number | boolean | null | JsonObject | JsonValue[];

const prisma = new PrismaClient();

const defaultWeights = {
  ta: 0.3,
  ml: 0.4,
  arb: 0.15,
  sentiment: 0.15
} satisfies JsonObject;

const defaultRiskParams = {
  maxDailyLossPct: 3,
  maxDrawdownPct: 10,
  maxPositionNotionalPct: 20,
  maxOpenPositions: 5,
  cooldownMinutesAfterLoss: 30,
  killSwitchEnabled: true,
  paperModeDefault: true
} satisfies JsonObject;

async function main(): Promise<void> {
  const email = process.env.SEED_ADMIN_EMAIL ?? "admin@trading-bot.local";
  const password = process.env.SEED_ADMIN_PASSWORD ?? "change-me-now";
  const passwordHash = await bcrypt.hash(password, 12);

  const admin = await prisma.user.upsert({
    where: { email },
    update: {
      passwordHash,
      role: "admin"
    },
    create: {
      email,
      passwordHash,
      role: "admin"
    }
  });

  await prisma.strategyConfig.upsert({
    where: { name: "default" },
    update: {
      enabled: true,
      weights: defaultWeights,
      thresholdBuy: new Decimal("0.6"),
      thresholdSell: new Decimal("-0.6"),
      riskParams: defaultRiskParams,
      updatedBy: admin.id
    },
    create: {
      name: "default",
      enabled: true,
      weights: defaultWeights,
      thresholdBuy: new Decimal("0.6"),
      thresholdSell: new Decimal("-0.6"),
      riskParams: defaultRiskParams,
      updatedBy: admin.id
    }
  });
}

await main()
  .then(async () => {
    await prisma.$disconnect();
  })
  .catch(async (error: unknown) => {
    console.error(error);
    await prisma.$disconnect();
    process.exit(1);
  });
