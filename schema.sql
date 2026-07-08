-- Credit Risk Dashboard schema
-- Run this once in Supabase SQL Editor (Project > SQL Editor > New query)

create table if not exists indicators (
    code text primary key,              -- internal short code, e.g. 'TED_SPREAD'
    name_kr text not null,
    name_en text not null,
    fred_series_id text,                -- FRED series id, e.g. 'BAMLH0A0HYM2'
    category text not null,             -- 'us_credit', 'us_vol', 'us_stress', 'kr_rates', 'kr_fx'
    unit text,                          -- '%', 'bp', 'index'
    higher_is_riskier boolean not null default true,
    priority text not null default 'P0',-- 'P0', 'P1', 'P2'
    notes text
);

create table if not exists indicator_values (
    id bigint generated always as identity primary key,
    indicator_code text not null references indicators(code) on delete cascade,
    date date not null,
    value numeric not null,
    inserted_at timestamptz not null default now(),
    unique (indicator_code, date)
);

create index if not exists idx_indicator_values_code_date
    on indicator_values (indicator_code, date desc);

-- seed P0 indicators (FRED, free)
insert into indicators (code, name_kr, name_en, fred_series_id, category, unit, higher_is_riskier, priority, notes)
values
    ('SOFR', '담보부 익일물 금융조달금리', 'Secured Overnight Financing Rate', 'SOFR', 'us_funding_component', '%', true, 'P0', 'SOFR_IORB_SPREAD 계산용 원시 컴포넌트, 2018-04-03부터'),
    ('IORB', '지준부리금리', 'Interest on Reserve Balances', 'IORB', 'us_funding_component', '%', true, 'P0', 'SOFR_IORB_SPREAD 계산용 원시 컴포넌트, 2021-07-29부터'),
    ('SOFR_IORB_SPREAD', 'SOFR-IORB 스프레드(자금조달 스트레스 근사)', 'SOFR - IORB spread proxy', null, 'us_stress', '%', true, 'P0', 'FRED에 SOFR-OIS 스프레드가 없어 SOFR - IORB로 직접 계산. IORB가 2021-07-29부터라 lookback 짧음 (2008/2020 backtest 불가)'),
    ('HY_SPREAD', '하이일드-국채 스프레드', 'ICE BofA US High Yield OAS', 'BAMLH0A0HYM2', 'us_credit', '%', true, 'P0', null),
    ('NFCI', '시카고 연은 금융상황지수', 'Chicago Fed NFCI', 'NFCI', 'us_stress', 'index', true, 'P0', '주간 데이터'),
    ('VIX', 'VIX 변동성지수', 'CBOE VIX', 'VIXCLS', 'us_vol', 'index', true, 'P0', null)
on conflict (code) do nothing;
