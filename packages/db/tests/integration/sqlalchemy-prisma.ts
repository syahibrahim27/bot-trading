import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { PrismaClient } from "@prisma/client";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const dbRoot = path.resolve(__dirname, "../..");
const pythonRoot = path.join(dbRoot, "python");

const prisma = new PrismaClient();
const symbol = `BTCUSDT_IT_${Date.now().toString()}`;
const openTime = new Date(Date.UTC(2026, 0, 1, 0, 0, 0));

const python = process.env.PYTHON_BIN ?? "python";
const result = spawnSync(
  python,
  [
    path.join(pythonRoot, "tests", "integration", "insert_candle.py"),
    "binance",
    symbol,
    "1m",
    openTime.toISOString()
  ],
  {
    cwd: dbRoot,
    env: {
      ...process.env,
      PYTHONPATH: pythonRoot
    },
    encoding: "utf8"
  }
);

if (result.status !== 0) {
  throw new Error(`SQLAlchemy insert failed:\n${result.stdout}\n${result.stderr}`);
}

const candle = await prisma.candle.findUniqueOrThrow({
  where: {
    exchange_symbol_timeframe_openTime: {
      exchange: "binance",
      symbol,
      timeframe: "oneMinute",
      openTime
    }
  }
});

if (candle.close.toString() !== "43000") {
  throw new Error(`Expected close=43000, got ${candle.close.toString()}`);
}

console.log(`ok sqlalchemy->prisma candle ${candle.symbol} ${candle.close.toString()}`);
await prisma.$disconnect();
