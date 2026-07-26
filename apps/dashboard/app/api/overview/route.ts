import { NextResponse } from "next/server";

import { emptyOverviewData, getOverviewData } from "@/lib/overview";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    return NextResponse.json(await getOverviewData());
  } catch {
    return NextResponse.json(emptyOverviewData());
  }
}
