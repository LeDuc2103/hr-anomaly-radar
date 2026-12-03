// Supabase Edge Function: Always-on SePay VietQR Webhook Receiver (0ms cold start)
// Deploy: supabase functions deploy sepay-webhook --no-verify-jwt
// Required secrets: SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, SEPAY_WEBHOOK_TOKEN

import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const ORDER_REGEX = /(HRR[0-9A-F]{10})/i;

function timingSafeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) {
    diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return diff === 0;
}

Deno.serve(async (req: Request) => {
  if (req.method !== "POST") {
    return new Response(JSON.stringify({ error: "Method not allowed" }), { status: 405 });
  }

  // 1. Verify SePay API Key header: "Authorization: Apikey <SEPAY_WEBHOOK_TOKEN>"
  const expectedToken = (Deno.env.get("SEPAY_WEBHOOK_TOKEN") ?? "").trim();
  const authHeader = (req.headers.get("authorization") ?? "").trim();
  const providedToken = authHeader.replace(/^Apikey\s+/i, "").trim();

  if (!expectedToken || !timingSafeEqual(providedToken, expectedToken)) {
    return new Response(JSON.stringify({ error: "Unauthorized webhook signature" }), { status: 401 });
  }

  let body: Record<string, unknown>;
  try {
    body = await req.json();
  } catch {
    return new Response(JSON.stringify({ error: "Invalid JSON payload" }), { status: 400 });
  }

  // Ignore outgoing transfers; SePay uses transferType === "in" for incoming payments
  if (String(body.transferType ?? "in").toLowerCase() !== "in") {
    return new Response(JSON.stringify({ success: true, ignored: "outgoing_transfer" }), { status: 200 });
  }

  const content = String(body.content ?? body.description ?? "");
  const match = content.match(ORDER_REGEX);
  const txId = String(body.id ?? body.referenceCode ?? "");
  const amount = Math.floor(Number(body.transferAmount ?? 0));

  const supabase = createClient(
    Deno.env.get("SUPABASE_URL") ?? "",
    Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? ""
  );

  if (!match || !txId) {
    // Money arrived that we cannot link to an order: keep it for manual refund/credit.
    const { error: logError } = await supabase.from("webhook_logs").upsert(
      { provider_tx_id: txId || null, payload: body, note: "no_matching_order_code" },
      { onConflict: "provider_tx_id", ignoreDuplicates: true }
    );
    if (logError) {
      return new Response(JSON.stringify({ success: false, error: logError.message }), { status: 500 });
    }
    return new Response(
      JSON.stringify({ success: true, ignored: "no_matching_order_code", txId }),
      { status: 200 }
    );
  }

  const { data, error } = await supabase.rpc("confirm_sepay_payment", {
    p_order_code: match[1].toUpperCase(),
    p_sepay_tx_id: txId,
    p_transfer_amount: amount,
    p_raw_payload: body,
  });

  if (error) {
    return new Response(JSON.stringify({ success: false, error: error.message }), { status: 500 });
  }

  return new Response(JSON.stringify({ success: true, result: data }), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
});
