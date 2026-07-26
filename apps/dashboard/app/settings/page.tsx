import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export default function SettingsPage() {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Settings</CardTitle>
        <CardDescription>Single-user profile controls for the first dashboard phase.</CardDescription>
      </CardHeader>
      <CardContent className="grid max-w-xl gap-4">
        <Label>Email<Input defaultValue="admin@example.com" /></Label>
        <Label>Change password<Input type="password" placeholder="New password" /></Label>
      </CardContent>
    </Card>
  );
}
