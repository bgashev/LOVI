// LOVI — приём анонимной статистики программы (Supabase Edge Function lovi-track, без JWT).
// Принимает случайный номер установки, ОС, версию и счётчики действий. Ссылки, имена файлов и IP не хранятся:
// из IP берётся только короткий необратимый отпечаток для защиты от накрутки, он удаляется через двое суток.
import { createClient } from "npm:@supabase/supabase-js@2";

const SB_URL = Deno.env.get("SUPABASE_URL") ?? "";
function serverKey(): string {
  const legacy = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY"); if (legacy) return legacy;
  const single = Deno.env.get("SUPABASE_SECRET_KEY"); if (single) return single;
  try { const all = JSON.parse(Deno.env.get("SUPABASE_SECRET_KEYS") ?? "{}"); return all.default ?? String(Object.values(all)[0] ?? ""); } catch { return ""; }
}
const sb = createClient(SB_URL, serverKey(), { auth: { persistSession: false } });
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const reply = (status: string, code = 200) =>
  new Response(JSON.stringify({ status }), { status: code, headers: { "Content-Type": "application/json" } });
const clean = (v: unknown, max: number) => String(v ?? "").replace(/[^\p{L}\p{N} ._()+-]/gu, "").slice(0, max);

async function stamp(ip: string): Promise<string> {
  const day = new Date().toISOString().slice(0, 10);
  const raw = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${day}|${serverKey().slice(-24)}|${ip}`));
  return Array.from(new Uint8Array(raw)).slice(0, 8).map((b) => b.toString(16).padStart(2, "0")).join("");
}

Deno.serve(async (req: Request) => {
  if (req.method !== "POST") return reply("method", 405);
  let body: Record<string, unknown>;
  try {
    const text = await req.text();
    if (text.length > 6000) return reply("big", 413);
    body = JSON.parse(text);
  } catch { return reply("bad", 400); }
  const id = String(body.id ?? "").toLowerCase();
  if (!UUID.test(id)) return reply("bad", 400);
  if (body.forget === true) { // пользователь выключил статистику: стираем всё о его установке
    const { error } = await sb.from("lovi_installs").delete().eq("id", id);
    return error ? reply("error", 500) : reply("ok");
  }
  const os = String(body.os ?? "");
  if (os !== "Windows" && os !== "macOS" && os !== "Linux") return reply("bad", 400);
  const events = body.events && typeof body.events === "object" && !Array.isArray(body.events) ? body.events : {};
  const ip = (req.headers.get("x-forwarded-for") ?? "").split(",")[0].trim() || "?";
  const { data, error } = await sb.rpc("lovi_track", {
    p_install: id, p_os: os, p_os_version: clean(body.os_version, 40), p_arch: clean(body.arch, 16),
    p_version: clean(body.version, 16), p_lang: clean(body.lang, 12), p_events: events, p_ip: await stamp(ip),
  });
  if (error) { console.error(error.message); return reply("error", 500); }
  return reply(String(data), data === "slow" ? 429 : 200);
});
