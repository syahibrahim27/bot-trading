"use client";

import { useQuery } from "@tanstack/react-query";

import { Badge } from "@/components/ui/badge";

type Health = {
  status: "ok" | "degraded";
  db: "ok" | "error";
  redis: "ok" | "error";
  streams: {
    signalTa: number;
    signalFinal: number;
  };
  latencyMs: number;
};

export function HealthIndicators() {
  const { data } = useQuery<Health>({
    queryKey: ["health"],
    queryFn: async () => {
      const response = await fetch("/api/health");
      return response.json();
    },
    refetchInterval: 15000
  });
  const health = data ?? {
    status: "degraded",
    db: "error",
    redis: "error",
    streams: { signalTa: 0, signalFinal: 0 },
    latencyMs: 0
  };
  const badges = [
    { name: "db", status: health.db },
    { name: "redis", status: health.redis },
    { name: "signal:ta", status: `${health.streams.signalTa}` },
    { name: "signal:final", status: `${health.streams.signalFinal}` },
    { name: "latency", status: `${health.latencyMs}ms` }
  ];
  return (
    <div className="flex flex-wrap gap-2">
      {badges.map(({ name, status }) => (
        <Badge key={name} variant={status === "ok" ? "default" : "secondary"}>
          {name}: {status}
        </Badge>
      ))}
    </div>
  );
}
