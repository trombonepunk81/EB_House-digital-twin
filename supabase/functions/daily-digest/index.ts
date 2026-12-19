// Supabase Edge Function: daily-digest. One file, no imports, so it can be pasted into the dashboard editor.
// Web Push (RFC 8291 aes128gcm payload encryption + RFC 8292 VAPID), using only Web Crypto.
const enc = new TextEncoder();

function b64u(buf: ArrayBuffer | Uint8Array): string {
  const b = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  let s = ''; for (const x of b) s += String.fromCharCode(x);
  return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
function unb64u(s: string): Uint8Array {
  s = s.replace(/-/g, '+').replace(/_/g, '/'); while (s.length % 4) s += '=';
  const bin = atob(s), out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}
function cat(...parts: Uint8Array[]): Uint8Array {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0)); let o = 0;
  for (const p of parts) { out.set(p, o); o += p.length; }
  return out;
}
async function hkdf(salt: Uint8Array, ikm: Uint8Array, info: Uint8Array, len: number): Promise<Uint8Array> {
  const key = await crypto.subtle.importKey('raw', ikm, 'HKDF', false, ['deriveBits']);
  return new Uint8Array(await crypto.subtle.deriveBits({ name: 'HKDF', hash: 'SHA-256', salt, info }, key, len * 8));
}

/** Make a new VAPID key pair: {publicKey (base64url, 65-byte point), privateJwk (JSON string)} */
async function newVapidKeys() {
  const kp = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
  const pub = new Uint8Array(await crypto.subtle.exportKey('raw', kp.publicKey));
  const jwk = await crypto.subtle.exportKey('jwk', kp.privateKey);
  return { publicKey: b64u(pub), privateJwk: JSON.stringify(jwk) };
}

async function vapidHeader(endpoint: string, publicKey: string, privateJwk: string, subject: string): Promise<string> {
  const aud = new URL(endpoint).origin;
  const header = b64u(enc.encode(JSON.stringify({ typ: 'JWT', alg: 'ES256' })));
  const claims = b64u(enc.encode(JSON.stringify({ aud, exp: Math.floor(Date.now() / 1000) + 12 * 3600, sub: subject })));
  const key = await crypto.subtle.importKey('jwk', JSON.parse(privateJwk), { name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign']);
  const sig = await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, key, enc.encode(header + '.' + claims));
  return `vapid t=${header}.${claims}.${b64u(sig)}, k=${publicKey}`;
}

/** Encrypt a payload for one subscription (aes128gcm, single record). Exported for tests. */
async function encryptPayload(p256dh: string, auth: string, payload: Uint8Array, salt?: Uint8Array, asKeys?: CryptoKeyPair) {
  const uaPublic = unb64u(p256dh), authSecret = unb64u(auth);
  const as = asKeys || await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
  const asPublic = new Uint8Array(await crypto.subtle.exportKey('raw', as.publicKey));
  const uaKey = await crypto.subtle.importKey('raw', uaPublic, { name: 'ECDH', namedCurve: 'P-256' }, false, []);
  const shared = new Uint8Array(await crypto.subtle.deriveBits({ name: 'ECDH', public: uaKey }, as.privateKey, 256));
  const ikm = await hkdf(authSecret, shared, cat(enc.encode('WebPush: info\0'), uaPublic, asPublic), 32);
  salt = salt || crypto.getRandomValues(new Uint8Array(16));
  const cek = await hkdf(salt, ikm, enc.encode('Content-Encoding: aes128gcm\0'), 16);
  const nonce = await hkdf(salt, ikm, enc.encode('Content-Encoding: nonce\0'), 12);
  const key = await crypto.subtle.importKey('raw', cek, 'AES-GCM', false, ['encrypt']);
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv: nonce }, key, cat(payload, new Uint8Array([2]))));
  const rs = new Uint8Array([0, 0, 16, 0]);                              // record size 4096
  return cat(salt, rs, new Uint8Array([asPublic.length]), asPublic, ct);
}

/** Send one push. Returns the push service's HTTP status (201 = accepted, 404/410 = subscription is gone). */
async function sendPush(sub: { endpoint: string; keys: { p256dh: string; auth: string } }, message: unknown,
  vapid: { publicKey: string; privateJwk: string; subject: string }): Promise<number> {
  const body = await encryptPayload(sub.keys.p256dh, sub.keys.auth, enc.encode(JSON.stringify(message)));
  const r = await fetch(sub.endpoint, {
    method: 'POST',
    headers: {
      'Content-Encoding': 'aes128gcm', 'Content-Type': 'application/octet-stream', TTL: '86400', Urgency: 'normal',
      Authorization: await vapidHeader(sub.endpoint, vapid.publicKey, vapid.privateJwk, vapid.subject),
    },
    body,
  });
  return r.status;
}

// ================= EB House Twin daily digest =================
// Runs hourly from pg_cron; at 8 AM Eastern it emails a digest and sends a push to every
// subscribed device when anything is overdue, due within a week, or a maintenance schedule is coming due.
// Also: GET ?action=vapid (public key for the app), POST ?action=test (push to the caller's devices),
// POST ?action=preview (send the digest to the caller now).
const env = (k: string) => (globalThis as any).Deno?.env.get(k) as string;
function serverKey(): string {                      // legacy service_role JWT, or the new sb_secret_ key
  const legacy = env('SUPABASE_SERVICE_ROLE_KEY'); if (legacy) return legacy;
  try { const k = JSON.parse(env('SUPABASE_SECRET_KEYS') || '{}'); return k.default || Object.values(k)[0] as string || ''; } catch { return ''; }
}
const SB = env('SUPABASE_URL'), SRK = serverKey();
const srv = (): Record<string, string> => SRK.startsWith('sb_') ? { apikey: SRK } : { apikey: SRK, Authorization: 'Bearer ' + SRK };
const APP = 'https://trombonepunk81.github.io/EB_House-digital-twin/';
const TZ = 'America/New_York', FROM = 'EB House Twin <onboarding@resend.dev>';
const CORS = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': 'authorization, apikey, content-type, x-cron-secret', 'Access-Control-Allow-Methods': 'GET, POST, OPTIONS' };
const json = (o: unknown, status = 200) => new Response(JSON.stringify(o), { status, headers: { ...CORS, 'Content-Type': 'application/json' } });

async function rest(path: string, opt: RequestInit = {}) {
  const r = await fetch(SB + '/rest/v1/' + path, { ...opt, headers: { ...srv(), 'Content-Type': 'application/json', ...(opt.headers || {}) } });
  if (!r.ok) throw new Error('db ' + r.status + ' ' + (await r.text()).slice(0, 200));
  return r.status === 204 || r.headers.get('content-length') === '0' ? null : r.json().catch(() => null);
}
async function secret(name: string): Promise<string | null> {
  const rows = await rest('app_secrets?select=value&name=eq.' + encodeURIComponent(name)); return rows?.[0]?.value ?? null;
}
async function vapidKeys() {
  let pub = await secret('vapid_public'), priv = await secret('vapid_private');
  if (!pub || !priv) {
    const k = await newVapidKeys();
    await rest('app_secrets?on_conflict=name', { method: 'POST', headers: { Prefer: 'resolution=ignore-duplicates' },
      body: JSON.stringify([{ name: 'vapid_public', value: k.publicKey }, { name: 'vapid_private', value: k.privateJwk }]) });
    pub = await secret('vapid_public'); priv = await secret('vapid_private');
  }
  return { publicKey: pub!, privateJwk: priv!, subject: 'mailto:emoryburch07@gmail.com' };
}
async function caller(req: Request): Promise<string | null> {          // email of the signed-in member making the call
  const tok = (req.headers.get('authorization') || '').replace(/^Bearer\s+/i, ''); if (!tok) return null;
  const r = await fetch(SB + '/auth/v1/user', { headers: { apikey: SRK, Authorization: 'Bearer ' + tok } });
  if (!r.ok) return null;
  const email = ((await r.json()).email || '').toLowerCase();
  const m = await rest('members?select=email&email=ilike.' + encodeURIComponent(email));
  return m?.length ? email : null;
}

const dayIn = (d: Date) => new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' }).format(d);
function addDays(day: string, n: number) { const [y, m, d] = day.split('-').map(Number); const x = new Date(Date.UTC(y, m - 1, d + n)); return x.toISOString().slice(0, 10); }
const fmt = (day: string) => new Date(day + 'T12:00:00Z').toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', timeZone: 'UTC' });
const esc = (s: string) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!));

type Item = { title: string; due: string; who?: string; note?: string };
export type Prefs = { email: string; time: string; days: number[]; email_on: boolean; push_on: boolean; ahead: number; scope: string; person: string | null; tz: string };
export const DEFAULT_PREFS = { time: '08:00', days: [0, 1, 2, 3, 4, 5, 6], email_on: true, push_on: true, ahead: 7, scope: 'all', person: null, tz: TZ };
export function digestItems(records: any[], names: Record<string, string>, today: string, o: { ahead?: number; person?: string | null } = {}) {
  const tasks = records.filter(r => r.kind === 'task').map(r => r.data).filter(Boolean);
  const assets = records.filter(r => r.kind === 'asset' && r.data);
  const open = tasks.filter(t => t.status === 'open');
  const week = addDays(today, o.ahead || 7);
  const mine = (t: any) => !o.person || !t.assignee || t.assignee === o.person || t.assignee === 'Everyone';
  const overdue: Item[] = [], dueToday: Item[] = [], due: Item[] = [], coming: Item[] = [];
  for (const t of open) {
    if (!t.due || !mine(t)) continue;
    const it = { title: t.title, due: t.due, who: t.assignee };
    if (t.due < today) overdue.push(it); else if (t.due === today) dueToday.push(it); else if (t.due <= week) due.push(it);
  }
  for (const r of assets) for (const sc of r.data.schedules || []) {
    if (!sc.next || sc.made === sc.next) continue;
    if (addDays(sc.next, -(+sc.lead || 0)) > today) continue;
    if (open.some(t => t.sched?.id === sc.id)) continue;
    coming.push({ title: sc.name + ' · ' + (r.data.name || names[r.id] || 'asset'), due: sc.next, note: 'the task appears in the app next time it opens' });
  }
  const by = (a: Item, b: Item) => a.due.localeCompare(b.due);
  overdue.sort(by); dueToday.sort(by); due.sort(by); coming.sort(by);
  return { overdue, dueToday, due, coming };
}
export function renderEmail(d: ReturnType<typeof digestItems>, today: string, ahead = 7) {
  const sec = (h: string, list: Item[], color: string) => !list.length ? '' :
    `<h3 style="margin:20px 0 6px;font:600 15px system-ui,sans-serif;color:${color}">${h}</h3><ul style="margin:0;padding-left:18px;font:15px/1.5 system-ui,sans-serif;color:#1c2a23">` +
    list.map(i => `<li><strong>${esc(i.title)}</strong> · ${esc(fmt(i.due))}${i.who ? ' · ' + esc(i.who) : ''}${i.note ? `<br><span style="color:#5d6b63;font-size:13px">${esc(i.note)}</span>` : ''}</li>`).join('') + '</ul>';
  const html = `<div style="max-width:560px;margin:0 auto;padding:8px">
    <p style="margin:0;font:600 13px system-ui,sans-serif;color:#5d6b63">EB House Twin · ${esc(fmt(today))}</p>
    ${sec('Overdue', d.overdue, '#c8452d')}${sec('Due today', d.dueToday, '#d9602a')}${sec('Due in the next ' + ahead + ' days', d.due, '#1c2a23')}${sec('Maintenance coming due', d.coming, '#2f6fd1')}
    <p style="margin:24px 0 8px;font:14px/1.5 system-ui,sans-serif;color:#5d6b63">On your phone, open the EB House Twin icon on your home screen. On a computer, use the button.</p>
    <p style="margin:0"><a href="${APP}" style="display:inline-block;background:#d9602a;color:#fff;text-decoration:none;padding:10px 16px;border-radius:8px;font:600 14px system-ui,sans-serif">Open in browser</a></p></div>`;
  const line = (i: Item) => `- ${i.title} · ${fmt(i.due)}${i.who ? ' · ' + i.who : ''}`;
  const text = [d.overdue.length ? 'Overdue\n' + d.overdue.map(line).join('\n') : '', d.dueToday.length ? 'Due today\n' + d.dueToday.map(line).join('\n') : '', d.due.length ? 'Due in the next ' + ahead + ' days\n' + d.due.map(line).join('\n') : '',
    d.coming.length ? 'Maintenance coming due\n' + d.coming.map(line).join('\n') : '', 'On your phone, open the EB House Twin icon on your home screen. In a browser: ' + APP].filter(Boolean).join('\n\n');
  const parts = [d.overdue.length && d.overdue.length + ' overdue', d.dueToday.length && d.dueToday.length + ' due today', d.due.length && d.due.length + (ahead === 7 ? ' due this week' : ' due in ' + ahead + ' days'), d.coming.length && d.coming.length + ' maintenance coming up'].filter(Boolean);
  return { html, text, summary: parts.join(', ') };
}

export function pushBody(d: ReturnType<typeof digestItems>, summary: string, max = 8) {
  const short = (day: string) => new Date(day + 'T12:00:00Z').toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
  const lines = [
    ...d.overdue.map(i => '• ' + i.title + ' (overdue)'),
    ...d.dueToday.map(i => '• ' + i.title + ' (today)'),
    ...d.due.map(i => '• ' + i.title + ' (' + short(i.due) + ')'),
    ...d.coming.map(i => '• ' + i.title + ' (due ' + short(i.due) + ')'),
  ];
  const shown = lines.slice(0, max), more = lines.length - shown.length;
  return [summary.charAt(0).toUpperCase() + summary.slice(1), ...shown, ...(more > 0 ? ['and ' + more + ' more'] : [])].join('\n');
}
async function modelNames() {
  const names: Record<string, string> = {};
  try {
    const m = await (await fetch(APP + 'model.json')).json();
    for (const L of m.levels) for (const k of ['rooms', 'elements', 'doors', 'windows']) for (const e of L[k] || []) names[e.id || e.guid] = e.name;
  } catch { /* names fall back to "asset" */ }
  return names;
}
async function pushAll(message: unknown, onlyEmail?: string) {
  const vapid = await vapidKeys();
  const subs = await rest('push_subs?select=endpoint,sub,email' + (onlyEmail ? '&email=ilike.' + encodeURIComponent(onlyEmail) : '')) || [];
  let sent = 0, gone = 0, failed = 0;
  for (const s of subs) {
    try {
      const st = await sendPush(s.sub, message, vapid);
      if (st >= 200 && st < 300) sent++;
      else if (st === 404 || st === 410) { gone++; await rest('push_subs?endpoint=eq.' + encodeURIComponent(s.endpoint), { method: 'DELETE' }); }
      else failed++;
    } catch { failed++; }
  }
  return { devices: subs.length, sent, gone, failed };
}
async function sendEmail(to: string[], subject: string, html: string, text: string) {
  const key = env('RESEND_API_KEY'); if (!key) return { ok: false, error: 'RESEND_API_KEY is not set' };
  const r = await fetch('https://api.resend.com/emails', { method: 'POST', headers: { Authorization: 'Bearer ' + key, 'Content-Type': 'application/json' },
    body: JSON.stringify({ from: FROM, to, subject, html, text }) });
  return r.ok ? { ok: true } : { ok: false, error: r.status + ' ' + (await r.text()).slice(0, 200) };
}
const timeIn = (d: Date, tz: string) => new Intl.DateTimeFormat('en-GB', { timeZone: tz, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(d);
const weekdayIn = (d: Date, tz: string) => ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].indexOf(new Intl.DateTimeFormat('en-US', { timeZone: tz, weekday: 'short' }).format(d));
function slotNow(d: Date, tz: string) {                       // the half-hour slot we're in, e.g. "08:00" or "08:30"
  const [h, m] = timeIn(d, tz).split(':').map(Number); return String(h).padStart(2, '0') + ':' + (m < 30 ? '00' : '30');
}
async function digestFor(p: Prefs, data: { records: any[]; names: Record<string, string> }, channels: { email: boolean; push: boolean }) {
  const today = dayIn(new Date()), d = digestItems(data.records, data.names, today, { ahead: p.ahead, person: p.scope === 'mine' ? p.person : null });
  const mail = renderEmail(d, today, p.ahead);
  const out: Record<string, unknown> = { email: p.email, today, summary: mail.summary || 'nothing due' };
  if (!mail.summary) return out;
  if (channels.email) out.mail = await sendEmail([p.email], 'EB House Twin: ' + mail.summary, mail.html, mail.text);
  if (channels.push) out.push = await pushAll({ title: 'Daily house tasks', body: pushBody(d, mail.summary), url: APP, tag: 'digest-' + today }, p.email);
  return out;
}
async function loadAll() {
  const [records, members, prefs, names] = await Promise.all([
    rest('records?select=kind,id,data&deleted=eq.false&kind=in.(task,asset)'), rest('members?select=email'),
    rest('notify_prefs?select=*'), modelNames()]);
  const byEmail: Record<string, any> = {}; for (const p of prefs || []) byEmail[p.email.toLowerCase()] = p;
  const people: Prefs[] = (members || []).map((m: any) => ({ ...DEFAULT_PREFS, ...(byEmail[m.email.toLowerCase()] || {}), email: m.email }));
  return { records: records || [], names, people };
}
async function runDigest(opts: { force?: boolean; onlyEmail?: string } = {}) {
  const now = new Date(), all = await loadAll(), results: unknown[] = [];
  for (const p of all.people) {
    if (opts.onlyEmail && p.email.toLowerCase() !== opts.onlyEmail.toLowerCase()) continue;
    if (opts.onlyEmail) { results.push(await digestFor(p, all, { email: true, push: p.push_on })); continue; }   // "Email me today's digest now"
    if (!opts.force) {
      if (!p.email_on && !p.push_on) continue;
      if (slotNow(now, p.tz) !== p.time || !p.days.includes(weekdayIn(now, p.tz))) continue;
      const day = dayIn(now);
      if ((await rest('digest_sent?select=day&email=eq.' + encodeURIComponent(p.email) + '&day=eq.' + day))?.length) continue;
      await rest('digest_sent', { method: 'POST', body: JSON.stringify({ email: p.email, day }) });
    }
    results.push(await digestFor(p, all, { email: p.email_on, push: p.push_on }));
  }
  if (opts.onlyEmail) return results[0] || { error: 'Not a household member.' };
  return { checked: all.people.length, sent: results };
}

// View-only share links (public.share_links): GET ?action=share&t=<token> returns the household's data,
// GET ?action=sharefile&t=<token>&id=<ref id> returns a one-hour signed URL for a photo or file. Read only.
async function shared(action: string, q: URLSearchParams): Promise<[unknown, number?]> {
  const t = q.get('t') || '';
  const link = /^[A-Za-z0-9_-]{16,64}$/.test(t) ? (await rest('share_links?select=token,label&revoked=eq.false&token=eq.' + encodeURIComponent(t)))?.[0] : null;
  if (!link) return [{ error: 'This view-only link is turned off or not valid. Ask for a new one.' }, 404];
  if (action === 'share') {
    try { await rest('share_links?token=eq.' + encodeURIComponent(t), { method: 'PATCH', body: JSON.stringify({ last_used: new Date().toISOString() }) }); } catch { /* not important */ }
    const records: unknown[] = [];
    for (let off = 0; ; off += 1000) {
      const page = await rest('records?select=kind,id,data&deleted=eq.false&kind=in.(task,asset,ref,config)&order=kind,id&limit=1000&offset=' + off) || [];
      records.push(...page); if (page.length < 1000) break;
    }
    return [{ records, label: link.label, at: new Date().toISOString() }];
  }
  const id = q.get('id') || '';
  const ref = (await rest('records?select=data&kind=eq.ref&deleted=eq.false&id=eq.' + encodeURIComponent(id)))?.[0];
  if (!ref || ref.data?.kind === 'link') return [{ error: 'not found' }, 404];
  const r = await fetch(SB + '/storage/v1/object/sign/files/' + encodeURIComponent(id), { method: 'POST', headers: { ...srv(), 'Content-Type': 'application/json' }, body: JSON.stringify({ expiresIn: 3600 }) });
  if (!r.ok) return [{ error: 'file ' + r.status }, 502];
  const s = await r.json();
  return [{ url: SB + '/storage/v1' + (s.signedURL || s.signedUrl) }];
}

// Nameplate scan: a signed-in member sends one photo of an equipment label plus the asset's field names;
// Claude reads it and returns values for those fields. Needs the ANTHROPIC_API_KEY Edge Function secret.
// Errors use 4xx codes on purpose: the Supabase gateway replaces 5xx function responses (without CORS headers),
// which Safari reports only as "Load failed".
const SCAN_MODEL = 'claude-sonnet-5-5';
async function scan(req: Request): Promise<[unknown, number?]> {
  const key = env('ANTHROPIC_API_KEY');
  if (!key) return [{ error: 'Scanning is not set up yet: add the ANTHROPIC_API_KEY secret in Supabase (Edge Functions > Secrets).' }, 424];
  const b = await req.json().catch(() => null) as any;
  const img = String(b?.image || '');
  if (!img || img.length > 8_000_000) return [{ error: 'Send one photo (JPEG or PNG, under about 6 MB).' }, 400];
  const fields = (Array.isArray(b.fields) ? b.fields : []).filter((f: any) => f && typeof f.name === 'string' && f.name.length < 60).slice(0, 40);
  if (!fields.length) return [{ error: 'No fields to fill.' }, 400];
  const props: Record<string, unknown> = {};
  fields.forEach((f: any) => props[f.name] = { type: 'string', description:
    f.type === 'date' ? 'Date as YYYY-MM-DD. If only the year and month are known, use day 01. Empty string if unknown.'
    : f.type === 'long' ? 'Multi-line text: every other rating, code and marking on the label, one item per line, with units.'
    : 'The value with units, as printed. Empty string if it is not on the label and cannot be decoded with confidence.' });
  const tool = { name: 'record_nameplate', description: 'Record what the nameplate says.', input_schema: { type: 'object', required: ['readable', 'fields', 'uncertain', 'notes'], properties: {
    readable: { type: 'boolean', description: 'False if the photo is not an equipment label or is too blurry to read.' },
    fields: { type: 'object', properties: props, additionalProperties: false },
    uncertain: { type: 'array', items: { type: 'string' }, description: 'Names of fields whose value was decoded or inferred rather than printed, or is partly unreadable. These get double-checked.' },
    notes: { type: 'string', description: 'One or two plain sentences: what the equipment is, and how any date or capacity was decoded.' } } } };
  const system = `You read equipment nameplates and rating labels from photos for a homeowner's maintenance app.
Fill the given fields only with what the label shows, or with what can be decoded with high confidence from well-known manufacturer conventions (for example Goodman, Amana and Daikin serials start with YYMM; a model's capacity code such as 030 means 30,000 BTU/h, which is 2.5 tons). Put every decoded, inferred or partly unreadable value in "uncertain". Never invent a value: leave the field empty instead. The photo may be rotated, mirrored or at an angle. Keep units as printed. Put everything else printed on the label (electrical ratings, pressures, certifications, part numbers) in the long-text field, one item per line.`;
  const r = await fetch('https://api.anthropic.com/v1/messages', { method: 'POST',
    headers: { 'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json' },
    body: JSON.stringify({ model: SCAN_MODEL, max_tokens: 2000, system, tools: [tool], tool_choice: { type: 'tool', name: 'record_nameplate' },
      messages: [{ role: 'user', content: [
        { type: 'image', source: { type: 'base64', media_type: b.mime === 'image/png' ? 'image/png' : 'image/jpeg', data: img } },
        { type: 'text', text: `Asset: ${String(b.asset || '').slice(0, 120)} (category: ${String(b.category || '').slice(0, 60)}). Read this nameplate.` }] }] }) });
  const j = await r.json().catch(() => ({})) as any;
  if (!r.ok) return [{ error: 'Claude API ' + r.status + ': ' + (j?.error?.message || 'request failed') }, 422];
  const out = (j.content || []).find((c: any) => c.type === 'tool_use')?.input;
  if (!out) return [{ error: 'Claude did not return a result. Try again.' }, 422];
  return [{ ...out, model: SCAN_MODEL, usage: j.usage }];
}

async function handler(req: Request): Promise<Response> {
  if (req.method === 'OPTIONS') return new Response('ok', { headers: CORS });
  const action = new URL(req.url).searchParams.get('action') || '';
  try {
    if (action === 'vapid') return json({ publicKey: (await vapidKeys()).publicKey });
    if (action === 'share' || action === 'sharefile') return json(...await shared(action, new URL(req.url).searchParams));
    if (action === 'scan') {
      if (!await caller(req)) return json({ error: 'Sign in as a household member first.' }, 401);
      return json(...await scan(req));
    }
    if (action === 'test' || action === 'preview') {
      const email = await caller(req); if (!email) return json({ error: 'Sign in as a household member first.' }, 401);
      if (action === 'test') return json(await pushAll({ title: 'Test', body: 'Notifications are working on this device.', url: APP, tag: 'test' }, email));
      return json(await runDigest({ force: true, onlyEmail: email }));
    }
    const cron = await secret('cron');
    if (!cron || req.headers.get('x-cron-secret') !== cron) return json({ error: 'not allowed' }, 403);
    const body = await req.json().catch(() => ({}));
    return json(await runDigest({ force: !!body.force }));
  } catch (e) {
    return json({ error: String((e as Error).message || e) }, 500);
  }
}
if ((globalThis as any).Deno) (globalThis as any).Deno.serve(handler);
