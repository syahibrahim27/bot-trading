"use client";

import { Power } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";

export function KillSwitchButton({ compact = false }: { compact?: boolean }) {
  const router = useRouter();
  const [pending, setPending] = useState(false);

  async function activate() {
    const first = window.confirm("Activate global kill switch?");
    if (!first) return;
    const second = window.confirm("Confirm halt: cancel open orders and stop new execution?");
    if (!second) return;
    setPending(true);
    const response = await fetch("/api/kill-switch", { method: "POST" });
    setPending(false);
    if (response.ok) {
      toast.success("Kill switch activated");
      router.refresh();
    } else {
      toast.error("Failed to activate kill switch");
    }
  }

  return (
    <Button variant="destructive" size={compact ? "sm" : "default"} disabled={pending} onClick={activate}>
      <Power data-icon="inline-start" />
      {compact ? "Halt" : "Activate Kill Switch"}
    </Button>
  );
}
