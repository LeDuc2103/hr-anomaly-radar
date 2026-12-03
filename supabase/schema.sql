-- ============================================================================
-- HR Anomaly Radar — Commercial Billing Schema (Supabase Postgres)
-- Run once in Supabase SQL Editor. Safe to re-run (idempotent DDL).
-- ============================================================================

-- 1. User profiles & active plan tier
create table if not exists public.user_profiles (
    user_id uuid primary key references auth.users(id) on delete cascade,
    email text not null,
    plan text not null default 'free' check (plan in ('free', 'pro', 'business')),
    plan_expires_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- 2. Pending & paid VietQR checkout orders
create table if not exists public.payment_orders (
    order_code text primary key,
    user_id uuid not null references auth.users(id) on delete cascade,
    target_plan text not null check (target_plan in ('pro', 'business')),
    amount_vnd integer not null check (amount_vnd > 0),
    status text not null default 'pending' check (status in ('pending', 'paid', 'expired')),
    sepay_tx_id text unique,
    paid_at timestamptz,
    created_at timestamptz not null default now()
);

-- 3. Monthly usage quota tracking (Vietnam ICT year_month)
create table if not exists public.usage_events (
    id bigserial primary key,
    user_id uuid not null references auth.users(id) on delete cascade,
    event_type text not null check (event_type in ('real_audit', 'ai_query')),
    year_month text not null,
    meta jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);
create index if not exists idx_usage_user_month on public.usage_events (user_id, event_type, year_month);

-- 4. Raw SePay webhook audit log (idempotent by provider_tx_id)
create table if not exists public.webhook_logs (
    id bigserial primary key,
    provider text not null default 'sepay',
    provider_tx_id text unique,
    payload jsonb not null,
    processed boolean not null default false,
    note text,
    received_at timestamptz not null default now()
);

-- Auto-create user_profiles row whenever a new auth.users account signs up
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer set search_path = public
as $$
begin
    insert into public.user_profiles (user_id, email, plan)
    values (new.id, coalesce(new.email, ''), 'free')
    on conflict (user_id) do nothing;
    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute procedure public.handle_new_user();

-- ============================================================================
-- Atomic Idempotent Payment Confirmation RPC (Prevents Double-Activation Race)
-- Called by Supabase Edge Function (sepay-webhook) & Backup Reconciliation
-- ============================================================================
create or replace function public.confirm_sepay_payment(
    p_order_code text,
    p_sepay_tx_id text,
    p_transfer_amount integer,
    p_raw_payload jsonb default '{}'::jsonb
)
returns jsonb
language plpgsql
security definer set search_path = public
as $$
declare
    v_order public.payment_orders%rowtype;
    v_new_expiry timestamptz;
    v_profile public.user_profiles%rowtype;
begin
    -- 1. Log webhook idempotently
    insert into public.webhook_logs (provider, provider_tx_id, payload, processed, note)
    values ('sepay', p_sepay_tx_id, coalesce(p_raw_payload, '{}'::jsonb), false, 'received')
    on conflict (provider_tx_id) do nothing;

    -- 2. If this provider_tx_id was already applied to an order, return idempotent OK
    if exists (select 1 from public.payment_orders where sepay_tx_id = p_sepay_tx_id) then
        return jsonb_build_object('ok', true, 'status', 'already_processed', 'order_code', p_order_code);
    end if;

    -- 3. Lock target order row to prevent concurrent double-credit
    select * into v_order
    from public.payment_orders
    where order_code = upper(trim(p_order_code))
    for update;

    if not found then
        update public.webhook_logs set note = 'order_not_found' where provider_tx_id = p_sepay_tx_id;
        return jsonb_build_object('ok', false, 'status', 'order_not_found', 'order_code', p_order_code);
    end if;

    if v_order.status = 'paid' then
        -- same transaction delivered twice concurrently: not a second payment
        if v_order.sepay_tx_id = p_sepay_tx_id then
            return jsonb_build_object('ok', true, 'status', 'already_processed', 'order_code', v_order.order_code);
        end if;
        update public.webhook_logs
        set note = format('repeat_payment_needs_review: %s', v_order.order_code)
        where provider_tx_id = p_sepay_tx_id;
        return jsonb_build_object('ok', true, 'status', 'already_paid', 'order_code', v_order.order_code);
    end if;

    if p_transfer_amount < v_order.amount_vnd then
        update public.webhook_logs
        set note = format('underpaid: got %s expected %s', p_transfer_amount, v_order.amount_vnd)
        where provider_tx_id = p_sepay_tx_id;
        return jsonb_build_object('ok', false, 'status', 'underpaid', 'expected', v_order.amount_vnd, 'received', p_transfer_amount);
    end if;

    -- A different plan is still active: never convert or discard paid days, handle manually
    select * into v_profile from public.user_profiles where user_id = v_order.user_id for update;
    if v_profile.plan not in ('free', v_order.target_plan)
       and (v_profile.plan_expires_at is null or v_profile.plan_expires_at > now()) then
        update public.webhook_logs
        set note = format('plan_conflict_needs_review: %s', v_order.order_code)
        where provider_tx_id = p_sepay_tx_id;
        return jsonb_build_object('ok', false, 'status', 'plan_conflict', 'order_code', v_order.order_code,
            'message', 'Đã nhận tiền nhưng bạn đang có gói khác còn hạn. Vui lòng liên hệ hỗ trợ.');
    end if;

    -- 4. Mark order paid & extend user subscription atomically (+30 days from max(now, current expiry))
    update public.payment_orders
    set status = 'paid',
        sepay_tx_id = p_sepay_tx_id,
        paid_at = now()
    where order_code = v_order.order_code;

    update public.user_profiles
    set plan = v_order.target_plan,
        plan_expires_at = greatest(coalesce(plan_expires_at, now()), now()) + interval '30 days',
        updated_at = now()
    where user_id = v_order.user_id
    returning plan_expires_at into v_new_expiry;

    update public.webhook_logs
    set processed = true, note = format('activated %s for %s', v_order.target_plan, v_order.order_code)
    where provider_tx_id = p_sepay_tx_id;

    return jsonb_build_object(
        'ok', true,
        'status', 'activated',
        'order_code', v_order.order_code,
        'plan', v_order.target_plan,
        'plan_expires_at', v_new_expiry
    );
end;
$$;

-- security definer + default grants would let anyone with the anon key self-activate a paid plan
revoke execute on function public.confirm_sepay_payment(text, text, integer, jsonb) from public, anon, authenticated;
grant execute on function public.confirm_sepay_payment(text, text, integer, jsonb) to service_role;

-- ============================================================================
-- Row-Level Security (Users can only read their own rows; mutations via service role)
-- ============================================================================
alter table public.user_profiles enable row level security;
alter table public.payment_orders enable row level security;
alter table public.usage_events enable row level security;
alter table public.webhook_logs enable row level security;

drop policy if exists "users_read_own_profile" on public.user_profiles;
create policy "users_read_own_profile" on public.user_profiles
    for select using (auth.uid() = user_id);

drop policy if exists "users_read_own_orders" on public.payment_orders;
create policy "users_read_own_orders" on public.payment_orders
    for select using (auth.uid() = user_id);

drop policy if exists "users_read_own_usage" on public.usage_events;
create policy "users_read_own_usage" on public.usage_events
    for select using (auth.uid() = user_id);
