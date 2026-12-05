// LOVI STUDIO ID: удаление своего аккаунта. Нужны действующий вход и пароль.
const URL_ = Deno.env.get("SUPABASE_URL")!;
const ANON = Deno.env.get("SUPABASE_ANON_KEY")!;
const SERVICE = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const admin = { apikey: SERVICE, Authorization: `Bearer ${SERVICE}` };

const answer = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

Deno.serve(async (req: Request) => {
  if (req.method !== "POST") return answer(405, { error_code: "method" });
  const bearer = req.headers.get("Authorization") ?? "";
  const who = await fetch(`${URL_}/auth/v1/user`, { headers: { apikey: ANON, Authorization: bearer } });
  if (!who.ok) return answer(401, { error_code: "session_not_found" });
  const user = await who.json();
  const body = await req.json().catch(() => ({}));
  const password = typeof body.password === "string" ? body.password : "";
  if (!password || !user.email) return answer(400, { error_code: "invalid_credentials" });

  const check = await fetch(`${URL_}/auth/v1/token?grant_type=password`, {
    method: "POST",
    headers: { apikey: ANON, "Content-Type": "application/json" },
    body: JSON.stringify({ email: user.email, password }),
  });
  if (check.status === 429) return answer(429, { error_code: "over_request_rate_limit" });
  const fresh = await check.json().catch(() => ({}));
  if (!check.ok || fresh.user?.id !== user.id) return answer(400, { error_code: "invalid_credentials" });

  const avatar = await fetch(`${URL_}/storage/v1/object/lovi-avatars/${user.id}/avatar.jpg`, {
    method: "DELETE",
    headers: admin,
  });
  // нет аватарки — не ошибка; сбой хранилища — не удаляем аккаунт, чтобы фото не осталось сиротой
  if (!avatar.ok && avatar.status >= 500) return answer(502, { error_code: "unexpected_failure" });
  const gone = await fetch(`${URL_}/auth/v1/admin/users/${user.id}`, { method: "DELETE", headers: admin });
  if (!gone.ok) return answer(502, { error_code: "unexpected_failure" });
  return answer(200, { status: "ok" });
});
