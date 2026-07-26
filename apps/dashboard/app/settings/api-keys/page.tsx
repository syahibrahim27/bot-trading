"use client";

import { useQuery } from "@tanstack/react-query";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

type ApiKeyRow = { id: string; exchange: string; label: string; key: string; createdAt: string };

export default function ApiKeysPage() {
  const { data = [] } = useQuery<ApiKeyRow[]>({
    queryKey: ["api-keys"],
    queryFn: async () => (await fetch("/api/api-keys")).json()
  });
  async function save(formData: FormData) {
    const response = await fetch("/api/api-keys", {
      method: "POST",
      body: JSON.stringify(Object.fromEntries(formData))
    });
    if (response.ok) toast.success("API key encrypted and saved");
    else toast.error("Save failed");
  }
  return (
    <div className="grid gap-4 lg:grid-cols-[420px_1fr]">
      <Card>
        <CardHeader>
          <CardTitle>Add API Key</CardTitle>
          <CardDescription>Secrets are encrypted and never returned in full.</CardDescription>
        </CardHeader>
        <CardContent>
          <form action={save} className="flex flex-col gap-4">
            <Label>Exchange<Input name="exchange" defaultValue="binance" /></Label>
            <Label>Label<Input name="label" /></Label>
            <Label>Key<Input name="key" /></Label>
            <Label>Secret<Input name="secret" type="password" /></Label>
            <Button>Save Key</Button>
          </form>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Stored Keys</CardTitle>
          <CardDescription>Masked active credentials.</CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader><TableRow><TableHead>Exchange</TableHead><TableHead>Label</TableHead><TableHead>Key</TableHead></TableRow></TableHeader>
            <TableBody>
              {data.map((row) => (
                <TableRow key={row.id}><TableCell>{row.exchange}</TableCell><TableCell>{row.label}</TableCell><TableCell>{row.key}</TableCell></TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
