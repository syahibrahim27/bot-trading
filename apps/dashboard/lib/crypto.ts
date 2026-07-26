import crypto from "node:crypto";

const algorithm = "aes-256-gcm";

function key() {
  return crypto
    .createHash("sha256")
    .update(process.env.API_KEY_ENCRYPTION_SECRET ?? "dashboard-dev-secret")
    .digest();
}

export function encryptSecret(value: string) {
  const nonce = crypto.randomBytes(12);
  const cipher = crypto.createCipheriv(algorithm, key(), nonce);
  const encrypted = Buffer.concat([cipher.update(value, "utf8"), cipher.final()]);
  const tag = cipher.getAuthTag();
  return {
    encrypted: Buffer.concat([encrypted, tag]).toString("base64"),
    nonce: nonce.toString("base64")
  };
}

export function maskSecret(value: string) {
  if (value.length <= 4) return "••••";
  return `••••${value.slice(-4)}`;
}
