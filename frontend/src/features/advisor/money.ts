export function goldToCopper(value: string): string {
  const match = /^(\d+)(?:[.,](\d{0,4}))?$/.exec(value.trim());
  if (!match) throw new Error("Indicá oro con hasta 4 decimales (1 copper = 0,0001g).");
  const amount = BigInt(match[1]) * 10000n + BigInt((match[2] ?? "").padEnd(4, "0"));
  if (amount > 9223372036854775807n) throw new Error("Importe fuera de rango.");
  return String(amount);
}
export function copperToGold(value: string): string {
  const n = BigInt(value);
  return `${n / 10000n}.${String(n % 10000n).padStart(4, "0")}`;
}
export function localTime(iso = new Date().toISOString()): string {
  const d = new Date(iso);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}
export function materials(value: string): Array<{ item_key: string; quantity: number }> {
  return value.split(/\r?\n/).map(x => x.trim()).filter(Boolean).map(line => {
    const parts = line.split(/\s+/);
    if (parts.length !== 2 || !/^[1-9]\d{0,5}$|^1000000$/.test(parts[1])) throw new Error("Usá una línea por material: ID cantidad. Ejemplo de formato: 14048 4.");
    return { item_key: parts[0], quantity: Number(parts[1]) };
  });
}
