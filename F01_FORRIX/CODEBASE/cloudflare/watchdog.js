// MURUS watchdog — cron Cloudflare qui relance le bot Modal s'il est tombe.
export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(check(env));
  },
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.pathname === "/check") {
      return check(env);
    }
    return new Response("murus watchdog", { status: 200 });
  },
};

async function check(env) {
  const url = new URL(env.WATCHDOG_URL);
  url.searchParams.set("token", env.WATCHDOG_TOKEN);
  const response = await fetch(url.toString(), {
    method: "GET",
    headers: { "User-Agent": "murus-watchdog/1" },
  });
  const body = await response.text();
  console.log("watchdog:", response.status, body.slice(0, 300));
  return new Response(body, {
    status: response.status,
    headers: { "Content-Type": "application/json" },
  });
}
