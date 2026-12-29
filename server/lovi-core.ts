// LOVI CORE — вход «любые 2 из 3» и сводка статистики (Supabase Edge Function lovi-core, без JWT).
// Способы те же, что в VOOB CORE: tg (QR/бот), pwd (почта + пароль), mail (код на почту), backup (резервный код).
// Пароль, почта и резервные коды общие с VOOB CORE: из core_config только читаем, резервный код гасится в core_backup.
// Свои таблицы: lovi_flow, lovi_sessions. Сессия появляется только после двух разных способов.
import { createClient } from "npm:@supabase/supabase-js@2";

const SB_URL = Deno.env.get("SUPABASE_URL") ?? "";
const BOT = Deno.env.get("TELEGRAM_BOT_TOKEN") ?? "";
const ADMIN = Number(Deno.env.get("ADMIN_TG_ID") ?? 0) || 702410323;
const RESEND_KEY = Deno.env.get("RESEND_API_KEY") ?? "";
const FROM_RAW = Deno.env.get("CORE_MAIL_FROM") ?? "onboarding@resend.dev";
const MAIL_FROM = `LOVI CORE <${FROM_RAW.match(/<([^>]+)>/)?.[1] ?? FROM_RAW}>`;
const ORIGINS = ["https://lovi.voob.kz", "https://bgashev.github.io"];
function serverKey(): string {
  const legacy = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY"); if (legacy) return legacy;
  const single = Deno.env.get("SUPABASE_SECRET_KEY"); if (single) return single;
  try { const all = JSON.parse(Deno.env.get("SUPABASE_SECRET_KEYS") ?? "{}"); return all.default ?? String(Object.values(all)[0] ?? ""); } catch { return ""; }
}
const db = createClient(SB_URL, serverKey(), { auth: { persistSession: false } });
const enc = new TextEncoder();
const hex = (b: ArrayBuffer | Uint8Array) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");
const sha256 = async (s: string) => hex(await crypto.subtle.digest("SHA-256", enc.encode(s)));
const IDLE = 30 * 60000, MAX = 8 * 3600000, FLOW_TTL = 15 * 60000, QR_TTL = 10 * 60000, MAIL_TTL = 10 * 60000;
const MAIL_TRIES = 3, MAIL_COOLDOWN = 30000, LOCK_FAILS = 6, LOCK_WINDOW = 15 * 60000, PBKDF_ITER = 210000, PWD_MAX = 128;
const NEED = 2;
const NAMES: Record<string, string> = { tg: "Telegram", pwd: "почта и пароль", mail: "код с почты", backup: "резервный код" };
type Flow = { id: string; created_at: string; data: Record<string, any> };

function safeEqual(a: string, b: string) {
  if (a.length !== b.length) return false;
  let r = 0; for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}
const ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
const randToken = () => { const b = crypto.getRandomValues(new Uint8Array(32)); return btoa(String.fromCharCode(...b)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); };
const randLogin = () => [...crypto.getRandomValues(new Uint8Array(12))].map((x) => ALPHA[x % ALPHA.length]).join("");
const randCode = () => String(crypto.getRandomValues(new Uint32Array(1))[0] % 1000000).padStart(6, "0");
const maskMail = (e: string) => { const [u, d] = String(e).split("@"); return (u?.[0] ?? "") + "•••@" + (d ?? ""); };
const hm = (t: number) => new Date(t + 5 * 3600000).toISOString().replace("T", " ").slice(0, 16) + " (UTC+5)";
async function tgSend(text: string) {
  try { await fetch(`https://api.telegram.org/bot${BOT}/sendMessage`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ chat_id: ADMIN, text }) }); } catch { /* бот недоступен: вход не ломаем */ }
}
async function cfg() { const { data } = await db.from("core_config").select("email, pwd_hash, pwd_salt").eq("id", 1).maybeSingle(); return data as any; }
// Замок общий с VOOB CORE: попытка записывается до проверки, поэтому пачка параллельных запросов его не обойдёт.
async function attempt(kind: string): Promise<number | null> {
  const { data, error } = await db.from("core_attempts").insert({ kind: "lovi_" + kind, ok: false }).select("id").single();
  if (error) return null;
  const { count } = await db.from("core_attempts").select("id", { count: "exact", head: true }).eq("ok", false).gte("at", new Date(Date.now() - LOCK_WINDOW).toISOString());
  return (count ?? 0) > LOCK_FAILS ? null : (data as any).id;
}
const passed = (id: number) => db.from("core_attempts").update({ ok: true }).eq("id", id);
async function derive(pwd: string, saltHex: string) {
  const key = await crypto.subtle.importKey("raw", enc.encode(pwd), "PBKDF2", false, ["deriveBits"]);
  const salt = new Uint8Array(saltHex.match(/../g)!.map((h) => parseInt(h, 16)));
  return hex(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt, iterations: PBKDF_ITER }, key, 256));
}
let botCache = "";
async function botName() {
  if (botCache) return botCache;
  try { const j = await (await fetch(`https://api.telegram.org/bot${BOT}/getMe`)).json(); botCache = j?.result?.username ?? "voobkz_bot"; } catch { botCache = "voobkz_bot"; }
  return botCache;
}
async function getFlow(body: any): Promise<Flow | null> {
  const f = body?.flow;
  if (typeof f !== "string" || f.length < 20 || f.length > 80) return null;
  const id = await sha256("loviflow:" + f);
  const { data } = await db.from("lovi_flow").select("id, created_at, data").eq("id", id).gt("expires_at", new Date().toISOString()).maybeSingle();
  return (data as Flow) ?? null;
}
const patch = (fl: Flow, add: Record<string, unknown>) => { fl.data = { ...fl.data, ...add }; return db.from("lovi_flow").update({ data: fl.data }).eq("id", fl.id); };
async function backupLeft() { const { count } = await db.from("core_backup").select("id", { count: "exact", head: true }).is("used_at", null); return count ?? 0; }
async function begin() {
  const now = Date.now();
  await db.from("lovi_flow").delete().lt("expires_at", new Date(now).toISOString());
  const { count } = await db.from("lovi_flow").select("id", { count: "exact", head: true }).gte("created_at", new Date(now - 10 * 60000).toISOString());
  if ((count ?? 0) > 40) return { error: "Слишком много попыток, подожди несколько минут" };
  const flow = randToken();
  const { error } = await db.from("lovi_flow").insert({ id: await sha256("loviflow:" + flow), expires_at: new Date(now + FLOW_TTL).toISOString(), data: { factors: [] } });
  if (error) return { error: "Не удалось начать вход" };
  const c = await cfg();
  return { status: "ok", flow, need: NEED, has_pwd: !!c?.pwd_hash, has_backup: (await backupLeft()) > 0 };
}
async function addFactor(fl: Flow, factor: string) {
  const set = [...new Set([...(fl.data.factors ?? []), factor])];
  if (set.length < NEED) { await patch(fl, { factors: set }); return { status: "need_more", factors: set, left: NEED - set.length }; }
  // заход гасится первым и атомарно: из одной попытки получается только одна сессия
  const { data: gone } = await db.from("lovi_flow").delete().eq("id", fl.id).select("id");
  if (!gone?.length) return { status: "flow_expired", error: "Попытка входа устарела — начни заново" };
  const token = randToken(), now = Date.now();
  const { error } = await db.from("lovi_sessions").insert({ token_hash: await sha256(token), expires_at: new Date(now + IDLE).toISOString(), methods: set.join("+") });
  if (error) return { error: "Не удалось создать сессию" };
  const left = await backupLeft();
  await tgSend(`🛡 Вход в LOVI CORE подтверждён.\nСпособы: ${set.map((x) => NAMES[x]).join(" + ")}\nВремя: ${hm(now)}${set.includes("backup") ? `\n\n⚠️ Использован резервный код (общий с VOOB CORE). Осталось: ${left}.` : ""}\n\nЕсли это не ты, поменяй почту и пароль в VOOB CORE.`);
  return { status: "ok", token, factors: set };
}
async function tgStart(fl: Flow) {
  if (fl.data.factors.includes("tg")) return { status: "have" };
  const code = randLogin();
  const { error } = await db.from("login_codes").insert({ code });
  if (error) return { error: "Не удалось создать код" };
  await patch(fl, { tg_code: code });
  return { status: "ok", code, link: `https://t.me/${await botName()}?start=login_${code}`, expires_in: QR_TTL / 1000 };
}
async function tgPoll(fl: Flow) {
  if (fl.data.factors.includes("tg")) return { status: "have", factors: fl.data.factors };
  if (!fl.data.tg_code) return { status: "expired" };
  const { data } = await db.from("login_codes").select("tg_id, created_at").eq("code", fl.data.tg_code).maybeSingle();
  if (!data || Date.now() - Date.parse(data.created_at) > QR_TTL) return { status: "expired" };
  if (!data.tg_id) return { status: "pending" };
  await db.from("login_codes").delete().eq("code", fl.data.tg_code);
  await patch(fl, { tg_code: null });
  if (Number(data.tg_id) !== ADMIN) return { status: "forbidden" };
  return await addFactor(fl, "tg");
}
async function pwdCheck(fl: Flow, body: any) {
  if (fl.data.factors.includes("pwd")) return { status: "have" };
  const id = await attempt("pwd");
  if (id === null) return { status: "locked" };
  const mail = String(body?.email ?? "").trim().toLowerCase(), pwd = String(body?.password ?? "");
  const c = await cfg();
  if (!c?.pwd_hash || !c?.pwd_salt) return { status: "nopwd" };
  const pOk = pwd.length >= 1 && pwd.length <= PWD_MAX && safeEqual(await derive(pwd, c.pwd_salt), c.pwd_hash);
  const mOk = safeEqual(await sha256("m:" + mail), await sha256("m:" + String(c.email ?? "").toLowerCase()));
  if (!(pOk && mOk)) return { status: "wrong" };
  await passed(id);
  return await addFactor(fl, "pwd");
}
async function mailStart(fl: Flow) {
  if (fl.data.factors.includes("mail")) return { status: "have" };
  if (fl.data.mail_at && Date.now() - fl.data.mail_at < MAIL_COOLDOWN) return { status: "soon" };
  if ((fl.data.mail_sent ?? 0) >= 5) return { status: "spent" };
  const c = await cfg();
  if (!c?.email) return { status: "error", error: "Почта не настроена" };
  const code = randCode();
  await patch(fl, { mail_hash: await sha256(`lovimail:${fl.id}:${code}`), mail_at: Date.now(), mail_tries: 0, mail_sent: (fl.data.mail_sent ?? 0) + 1 });
  let ok = false;
  if (RESEND_KEY) {
    const html = `<div style="font-family:system-ui,-apple-system,Segoe UI,sans-serif;background:#0b0b0d;color:#e9e9ee;padding:32px;border-radius:16px;max-width:440px"><div style="letter-spacing:.3em;font-size:13px;color:#8b8b96">LOVI CORE</div><p style="font-size:15px;margin:18px 0 8px">Код для входа в LOVI CORE:</p><div style="font-size:34px;letter-spacing:.35em;font-weight:600;margin:8px 0 18px">${code}</div><p style="font-size:12px;color:#8b8b96;margin:0">Код действует 10 минут и работает один раз. Если это не ты, никому его не называй.</p></div>`;
    try {
      const r = await fetch("https://api.resend.com/emails", { method: "POST", headers: { Authorization: `Bearer ${RESEND_KEY}`, "Content-Type": "application/json" }, body: JSON.stringify({ from: MAIL_FROM, to: [c.email], subject: `LOVI CORE · ${code}`, html }) });
      ok = r.ok; if (!ok) console.error("resend", r.status);
    } catch (e) { console.error(e); }
  }
  return { status: ok ? "sent" : "undelivered", to: maskMail(c.email) };
}
async function mailCheck(fl: Flow, codeIn: unknown) {
  if (fl.data.factors.includes("mail")) return { status: "have" };
  if (!fl.data.mail_hash || Date.now() - fl.data.mail_at > MAIL_TTL) return { status: "expired" };
  const tries = Number(fl.data.mail_tries ?? 0);
  if (tries >= MAIL_TRIES) return { status: "spent" };
  const id = await attempt("mail");
  if (id === null) return { status: "locked" };
  // счётчик меняется только если с момента чтения его никто не тронул
  const next = { ...fl.data, mail_tries: tries + 1 };
  const { data: mine } = await db.from("lovi_flow").update({ data: next }).eq("id", fl.id).eq("data->>mail_tries", String(tries)).select("id");
  if (!mine?.length) return { status: "soon" };
  fl.data = next;
  const code = String(codeIn ?? "").replace(/\D/g, "");
  if (code.length !== 6 || !safeEqual(await sha256(`lovimail:${fl.id}:${code}`), fl.data.mail_hash)) {
    return { status: tries + 1 >= MAIL_TRIES ? "spent" : "wrong", left: MAIL_TRIES - tries - 1 };
  }
  await passed(id);
  await patch(fl, { mail_hash: null });
  return await addFactor(fl, "mail");
}
async function backupCheck(fl: Flow, codeIn: unknown) {
  if (fl.data.factors.includes("backup")) return { status: "have" };
  const id = await attempt("backup");
  if (id === null) return { status: "locked" };
  const n = String(codeIn ?? "").toUpperCase().replace(/[^A-Z0-9]/g, "");
  if (n.length !== 10) return { status: "wrong" };
  const { data } = await db.from("core_backup").update({ used_at: new Date().toISOString() }).eq("code_hash", await sha256("backup:" + n)).is("used_at", null).select("id");
  if (!data?.length) return { status: "wrong" };
  await passed(id);
  return await addFactor(fl, "backup");
}
async function session(body: any): Promise<string | null> {
  const tok = body?.token;
  if (typeof tok !== "string" || tok.length < 20 || tok.length > 80) return null;
  const th = await sha256(tok);
  const { data: s } = await db.from("lovi_sessions").select("created_at, expires_at").eq("token_hash", th).maybeSingle();
  if (!s) return null;
  const now = Date.now(), born = Date.parse(s.created_at);
  if (now > Date.parse(s.expires_at) || now - born > MAX) { await db.from("lovi_sessions").delete().eq("token_hash", th); return null; }
  await db.from("lovi_sessions").update({ expires_at: new Date(Math.min(now + IDLE, born + MAX)).toISOString() }).eq("token_hash", th);
  return th;
}

Deno.serve(async (req: Request) => {
  const o = req.headers.get("origin") ?? "";
  const CORS = { "Access-Control-Allow-Origin": ORIGINS.includes(o) ? o : ORIGINS[0], "Vary": "Origin",
    "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type", "Access-Control-Allow-Methods": "POST, OPTIONS", "Cache-Control": "no-store" };
  const json = (b: unknown, s = 200) => new Response(JSON.stringify(b), { status: s, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8" } });
  if (req.method === "OPTIONS") return new Response("ok", { headers: CORS });
  if (req.method !== "POST") return json({ app: "LOVI CORE", ok: true });
  try {
    const body = await req.json().catch(() => ({}));
    const a = String(body?.action ?? "");
    if (a === "auth_begin") return json(await begin());
    if (a.startsWith("auth_")) {
      const fl = await getFlow(body);
      if (!fl) return json({ status: "flow_expired", error: "Попытка входа устарела — начни заново" });
      switch (a) {
        case "auth_tg_start": return json(await tgStart(fl));
        case "auth_tg_poll": return json(await tgPoll(fl));
        case "auth_pwd": return json(await pwdCheck(fl, body));
        case "auth_mail_start": return json(await mailStart(fl));
        case "auth_mail_verify": return json(await mailCheck(fl, body?.code));
        case "auth_backup": return json(await backupCheck(fl, body?.code));
      }
      return json({ error: "Неизвестное действие" }, 400);
    }
    const th = await session(body);
    if (!th) return json({ error: "Сессия истекла — войди заново", expired: true }, 401);
    if (a === "stats") {
      const { data, error } = await db.rpc("lovi_stats", { p_days: Math.trunc(Number(body.days)) || 30 });
      if (error) { console.error(error.message); return json({ error: "Не удалось собрать статистику" }, 500); }
      return json({ status: "ok", stats: data });
    }
    if (a === "people") {
      // имена и почты аккаунтов LOVI ID: только после входа «2 из 3», функция базы доступна одному service_role
      const { data, error } = await db.rpc("lovi_people");
      if (error) { console.error(error.message); return json({ error: "Не удалось получить пользователей" }, 500); }
      return json({ status: "ok", people: data });
    }
    if (a === "logout") { await db.from("lovi_sessions").delete().eq("token_hash", th); return json({ status: "ok" }); }
    return json({ error: "Неизвестное действие" }, 400);
  } catch (e) {
    console.error(e);
    return json({ error: "Внутренняя ошибка сервера" }, 500);
  }
});
