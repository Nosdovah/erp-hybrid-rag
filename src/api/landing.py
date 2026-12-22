"""Landing page sederhana untuk demo live ERP Hybrid RAG."""

LANDING_HTML = """<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ERP Hybrid RAG — Live Demo</title>
<style>
  :root { color-scheme: dark; --bg:#0b1020; --card:#121a2f; --line:#24324d; --text:#e8eefc; --muted:#9fb0cf; --accent:#7dd3fc; --ok:#34d399; --bad:#fb7185; --warn:#fbbf24; }
  * { box-sizing: border-box; }
  body { margin:0; font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background: radial-gradient(1200px 500px at 80% -10%, #1e3a5f 0%, var(--bg) 55%); color: var(--text); line-height:1.55; }
  main { max-width: 980px; margin: 0 auto; padding: 40px 20px 64px; }
  h1 { font-size: clamp(2rem, 4vw, 3rem); margin: 0 0 8px; letter-spacing: -0.03em; }
  h2 { margin-top: 36px; font-size: 1.15rem; color: var(--accent); }
  .lead { color: var(--muted); margin: 0 0 18px; font-size: 1.05rem; }
  .badges { display:flex; flex-wrap:wrap; gap:8px; margin: 14px 0 24px; }
  .badge { border:1px solid var(--line); background:#0e1729; color:var(--muted); padding:5px 10px; border-radius:999px; font-size:.8rem; }
  .badge.live { color: var(--ok); border-color:#14532d; }
  .panel { background: rgba(18,26,47,.9); border:1px solid var(--line); border-radius:16px; padding:20px; margin: 14px 0 20px; box-shadow: 0 16px 50px rgba(0,0,0,.25); }
  textarea { width:100%; min-height:86px; resize:vertical; background:#0a1222; color:var(--text); border:1px solid var(--line); border-radius:10px; padding:12px; font:inherit; }
  button { cursor:pointer; border:1px solid #2b4a6f; background:#0f2238; color:var(--text); padding:9px 14px; border-radius:10px; font:inherit; }
  button:hover { border-color: var(--accent); }
  button.primary { background: linear-gradient(135deg,#0ea5e9,#2563eb); border-color:#38bdf8; font-weight:600; }
  .row { display:flex; flex-wrap:wrap; gap:8px; margin:10px 0; }
  .answer { white-space:pre-wrap; margin-top:14px; }
  .meta { color:var(--muted); font-size:.86rem; margin-top:8px; }
  .pill { display:inline-block; padding:2px 9px; border-radius:999px; font-size:.78rem; font-weight:600; }
  .pill.ok { background:#052e1b; color:var(--ok); }
  .pill.bad { background:#3b0d16; color:var(--bad); }
  .pill.warn { background:#3a2a05; color:var(--warn); }
  .cite { border-left:3px solid #38bdf8; padding:8px 12px; margin:8px 0; background:#0b1628; border-radius:0 8px 8px 0; font-size:.9rem; }
  .cite small { color:var(--muted); }
  table { width:100%; border-collapse:collapse; font-size:.9rem; margin-top:8px; }
  th, td { text-align:left; border-bottom:1px solid var(--line); padding:8px 6px; }
  th { color:var(--muted); font-weight:500; }
  a { color: var(--accent); }
  code { background:#0a1222; padding:2px 6px; border-radius:6px; }
  .links a { margin-right:16px; }
</style>
</head>
<body>
<main>
  <div class="badges"><span class="badge live">● LIVE on Vercel</span><span class="badge">FastAPI</span><span class="badge">Hybrid Retrieval</span><span class="badge">Grounded + Citations</span></div>
  <h1>ERP Hybrid RAG</h1>
  <p class="lead">Sistem tanya-jawab dokumen ERP (katalog SKU, SOP gudang, regulasi) dengan dense + BM25 + RRF, reranker, sitasi, dan penolakan eksplisit saat informasi tidak ada di korpus.</p>

  <div class="panel">
    <strong>Coba pertanyaan</strong>
    <div class="row">
      <button onclick="ask('Sebutkan spesifikasi teknis lengkap SKU-ELC-8849-B.','SKU-ELC-8849-B')">Cek SKU-ELC-8849-B</button>
      <button onclick="ask('Berapa toleransi selisih kuantitas saat penerimaan barang?')">Toleransi penerimaan</button>
      <button onclick="ask('Apa prosedur retur untuk barang rusak tersembunyi?')">Prosedur retur</button>
      <button onclick="ask('Berapa harga jual SKU-ELC-8849-B di marketplace?')">Harga jual (negatif)</button>
    </div>
    <textarea id="q" placeholder="Tulis pertanyaan tentang SKU, SOP, atau regulasi ERP...">Sebutkan spesifikasi teknis lengkap SKU-ELC-8849-B.</textarea>
    <div class="row">
      <button class="primary" onclick="submit()">Tanya</button>
      <button onclick="document.getElementById('q').value=''">Bersihkan</button>
    </div>
    <div id="out"></div>
  </div>

  <h2>Kenapa proyek ini relevan untuk AI Engineer</h2>
  <p class="lead">Bukan sekadar “panggil LLM”: ada retrieval hibrida, evaluasi terukur, guardrail anti-halusinasi, sitasi, dan API produksi yang bisa diuji.</p>
  <table>
    <tr><th>Komponen</th><th>Bukti</th></tr>
    <tr><td>Hybrid retrieval</td><td>Dense + BM25 + weighted RRF + reranker; SKU exact-match recall naik dari 0,571 ke 1,000.</td></tr>
    <tr><td>Grounded generation</td><td>Jawaban selalu membawa sitasi; pertanyaan di luar korpus → <code>refused=true</code>.</td></tr>
    <tr><td>Evaluation</td><td>Benchmark RAGAS-style pada 18 pertanyaan; metrik tersimpan di <code>eval/benchmark_results.json</code>.</td></tr>
    <tr><td>Production API</td><td>FastAPI, request-id, audit log JSONL, error terstruktur, OpenAPI di <code>/docs</code>.</td></tr>
    <tr><td>QA</td><td>145 unit/integration tests, test negatif, prompt-injection, dan skenario retur.</td></tr>
  </table>

  <h2>Link</h2>
  <div class="links">
    <a href="/simulation">Workflow Simulator</a>
    <a href="/simulation#code-flow">Code Flow Explorer</a>
    <a href="/docs">Swagger / OpenAPI</a>
    <a href="https://github.com/Nosdovah/erp-hybrid-rag">GitHub</a>
    <a href="https://github.com/Nosdovah/erp-hybrid-rag/blob/main/README.md">README & benchmark</a>
  </div>
</main>
<script>
const out = document.getElementById('out');
function esc(s){ return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function ask(text, sku){ document.getElementById('q').value = text; submit(sku); }
async function submit(sku){
  const q = document.getElementById('q').value.trim();
  if(!q) return;
  out.innerHTML = '<p class="meta">Mencari jawaban…</p>';
  const body = {question:q, top_k:6};
  if(sku) body.sku_code = sku;
  try {
    const r = await fetch('/api/v1/query', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    const d = await r.json();
    if(!r.ok) { out.innerHTML = '<p class="meta">Error: '+esc(JSON.stringify(d))+'</p>'; return; }
    const refused = d.refused ? '<span class="pill bad">DITOLAK</span>' : '<span class="pill ok">TERJAWAB</span>';
    let html = '<div class="answer"><strong>'+refused+'</strong> '+esc(d.answer)+'</div>';
    html += '<div class="meta">confidence_status: <strong>'+esc(d.confidence_status)+'</strong> · confidence: '+esc(d.confidence)+' · threshold: '+esc(d.confidence_threshold)+' · citations: '+esc((d.citations||[]).length)+'</div>';
    if(d.refusal_reason) html += '<p class="meta">Alasan: '+esc(d.refusal_reason)+'</p>';
    for(const c of (d.citations||[])) { html += '<div class="cite"><strong>'+esc(c.source_doc)+'</strong> — '+esc(c.section_ref||'')+'<br><small>'+esc(c.snippet||'')+'</small></div>'; }
    out.innerHTML = html;
  } catch(e) { out.innerHTML = '<p class="meta">Gagal memanggil API: '+esc(e)+'</p>'; }
}
</script>
</body>
</html>"""
