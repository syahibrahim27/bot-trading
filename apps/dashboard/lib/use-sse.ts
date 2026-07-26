"use client";

import { useEffect, useState } from "react";

export function useSse<T>(url: string, initial: T[]) {
  const [items, setItems] = useState<T[]>(initial);

  useEffect(() => {
    const eventSource = new EventSource(url);
    eventSource.addEventListener("message", (event) => {
      const next = JSON.parse(event.data) as T;
      setItems((current) => [next, ...current].slice(0, 100));
    });
    return () => eventSource.close();
  }, [url]);

  return items;
}
